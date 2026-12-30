// SPDX-License-Identifier: GPL-3.0-only
// ALSA extplug over the stock null PCM. Keep time without opening the codec.
// The game process never sets a mixer control. The foreground service owns it.
#include <alsa/asoundlib.h>
#include <alsa/pcm_external.h>
#include <time.h>
#include <stdint.h>
#include <fcntl.h>
#include <unistd.h>

#define NS 1000000000LL
#ifndef PERMIT
#define PERMIT "/etc/alsa/aurora.play"
#endif
struct clocked {
    snd_pcm_extplug_t ext;
    snd_pcm_t *out;
    int64_t deadline,retry_at;
    int failed;
    unsigned busy;
    unsigned fade,accepted;
    int16_t last[2];
    int16_t buffer[1024*2];
};
static int64_t now_ns(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC,&t);
    return (int64_t)t.tv_sec*NS+t.tv_nsec;
}
// Keep hardware open across prepare/resume when the format is unchanged.
// On an ordinary close, slope the last accepted stereo frame towards zero.
// The physical output is non-blocking. Bound both tail writes and drain.
static void finish(struct clocked *c) {
    if (!c->out || !c->accepted || access(PERMIT,F_OK)!=0) return;
    int64_t end=now_ns()+80000000LL;
    unsigned fade=c->fade, sent=0;
    if (!fade) return;
    for (unsigned i=0;i<fade;i++)
        for (unsigned ch=0;ch<2;ch++)
            c->buffer[2*i+ch]=(int32_t)c->last[ch]*(int)(fade-i-1)/(int)fade;
    while (sent<fade && now_ns()<end && !access(PERMIT,F_OK)) {
        snd_pcm_sframes_t n=snd_pcm_writei(c->out,c->buffer+2*sent,fade-sent);
        if (n>0) sent+=(unsigned)n;
        else if (n==-EAGAIN || n==0) usleep(1000);
        else return;
    }
    while (now_ns()<end && !access(PERMIT,F_OK)) {
        if (snd_pcm_drain(c->out)!=-EAGAIN) break;
        usleep(1000);
    }
}
static void disconnect(struct clocked *c) {
    if (c->out) {
        snd_pcm_drop(c->out);
        snd_pcm_close(c->out);
        c->out=NULL;
    }
    c->accepted=c->busy=0;
    c->retry_at=0;
}
static int prepare(snd_pcm_extplug_t *ext) {
    struct clocked *c=ext->private_data;
    c->deadline=0;
    if (access(PERMIT,F_OK)!=0) {
        disconnect(c);
        c->failed=0;
    }
    return 0;
}
static int reset(snd_pcm_extplug_t *ext) {
    struct clocked *c=ext->private_data;
    finish(c);
    disconnect(c);
    c->deadline=c->failed=0;
    return 0;
}
static int destroy(snd_pcm_extplug_t *ext) {
    reset(ext);
    free(ext->private_data);
    return 0;
}
static void play(struct clocked *c, unsigned count) {
    if (access(PERMIT,F_OK)!=0) {
        disconnect(c);
        c->failed=0;
        return;
    }
    if (!c->out) {
        // A previous owner may still be draining. Only retry transient
        // contention, never cycle a device which opened but failed setup.
        if (c->failed || now_ns()<c->retry_at) return;
        snd_pcm_t *out=NULL;
        int err=snd_pcm_open(&out,"aurora_output",SND_PCM_STREAM_PLAYBACK,SND_PCM_NONBLOCK);
        if (err<0) {
            if ((err==-EBUSY || err==-EAGAIN) && c->busy<3)
                c->retry_at=now_ns()+(40000000LL << c->busy++);
            else c->failed=1;
            return;
        }
        c->out=out;
        if (snd_pcm_set_params(out,SND_PCM_FORMAT_S16_LE,SND_PCM_ACCESS_RW_INTERLEAVED,
                              2,c->ext.rate,1,48000)<0) {
            c->failed=1;
            disconnect(c);
            return;
        }
        c->failed=0;
        c->fade=c->ext.rate/125;  // 8 ms at normal playback rates
        if (c->fade>1024) c->fade=1024;
    }
    for (unsigned i=0;i<count && c->accepted+i<c->fade;i++) {
        for (unsigned ch=0;ch<2;ch++)
            c->buffer[2*i+ch]=(int32_t)c->buffer[2*i+ch]*(int)(c->accepted+i)/(int)c->fade;
    }
    unsigned sent=0;
    while (sent<count) {
        snd_pcm_sframes_t n=snd_pcm_writei(c->out,c->buffer+sent*2,count-sent);
        if (n>0) {
            sent+=(unsigned)n;
            c->last[0]=c->buffer[sent*2-2];
            c->last[1]=c->buffer[sent*2-1];
            if (c->accepted<c->fade) c->accepted+=(unsigned)n;
            continue;
        }
        if (n==-EAGAIN || n==0) break;
        if (snd_pcm_recover(c->out,(int)n,1)<0) {
            disconnect(c);
            c->failed=1;
        }
        break;
    }
}
static snd_pcm_sframes_t transfer(snd_pcm_extplug_t *ext,
        const snd_pcm_channel_area_t *dst,snd_pcm_uframes_t doff,
        const snd_pcm_channel_area_t *src,snd_pcm_uframes_t off,snd_pcm_uframes_t size) {
    struct clocked *c=ext->private_data;
    if (!ext->rate) return -EINVAL;
    snd_pcm_channel_area_t areas[2]={{c->buffer,0,32},{c->buffer,16,32}};
    snd_pcm_uframes_t done=0;
    while (done<size) {
        unsigned n=size-done>512 ? 512 : (unsigned)(size-done);
        int64_t now=now_ns();
        if (c->deadline < now-30000000LL) c->deadline=now;
        c->deadline+=(int64_t)n*NS/ext->rate;
        if (snd_pcm_areas_copy(areas,0,src,off+done,2,n,SND_PCM_FORMAT_S16_LE)<0) return -EINVAL;
        snd_pcm_areas_silence(dst,doff+done,2,n,SND_PCM_FORMAT_S16_LE);
        play(c,n);
        struct timespec end={c->deadline/NS,c->deadline%NS};
        while(clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&end,NULL)==EINTR) {}
        done+=n;
    }
    return size;
}
static const snd_pcm_extplug_callback_t callbacks={
    .transfer=transfer,.close=destroy,.hw_free=reset,.init=prepare
};
SND_PCM_PLUGIN_DEFINE_FUNC(aurora) {
    snd_config_t *slave=NULL;
    if (stream!=SND_PCM_STREAM_PLAYBACK || snd_config_search(conf,"slave",&slave)<0) return -EINVAL;
    struct clocked *c=calloc(1,sizeof *c);
    if (!c) return -ENOMEM;
    c->ext=(snd_pcm_extplug_t){.version=SND_PCM_EXTPLUG_VERSION,.name="Aurora clock",
        .callback=&callbacks,.private_data=c};
    int result=snd_pcm_extplug_create(&c->ext,name,root,slave,stream,mode);
    if (result<0) {free(c);return result;}
    if ((result=snd_pcm_extplug_set_param(&c->ext,SND_PCM_EXTPLUG_HW_FORMAT,SND_PCM_FORMAT_S16_LE))<0 ||
        (result=snd_pcm_extplug_set_param(&c->ext,SND_PCM_EXTPLUG_HW_CHANNELS,2))<0 ||
        (result=snd_pcm_extplug_set_slave_param(&c->ext,SND_PCM_EXTPLUG_HW_FORMAT,SND_PCM_FORMAT_S16_LE))<0 ||
        (result=snd_pcm_extplug_set_slave_param(&c->ext,SND_PCM_EXTPLUG_HW_CHANNELS,2))<0) {
        snd_pcm_extplug_delete(&c->ext);
        return result;
    }
    *pcmp=c->ext.pcm;
    return 0;
}
SND_PCM_PLUGIN_SYMBOL(aurora);
