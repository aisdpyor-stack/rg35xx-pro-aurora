// SPDX-License-Identifier: GPL-3.0-only
// Software-only probe. Null slave and null or raw-file output in an isolated system.
#include <alsa/asoundlib.h>
#include <time.h>
#include <unistd.h>
#include <assert.h>
static double gettime(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC,&t);
    return t.tv_sec+t.tv_nsec*1e-9;
}
// The fixture's loudest sample is deliberately constant to expose abrupt edges.
static int verify_raw(unsigned hz) {
    FILE *f=fopen("/etc/alsa/aurora-test.raw","rb");
    if (!f) return 9;
    int16_t sample[2];
    int first=-1,peak=0,prev=0,step=0,frames=0;
    while (fread(sample,sizeof sample,1,f)==1) {
        if (sample[0]!=sample[1]) {fclose(f);return 10;}
        if (!frames) first=sample[0];
        if (abs(sample[0])>peak) peak=abs(sample[0]);
        if (abs(sample[0]-prev)>step) step=abs(sample[0]-prev);
        prev=sample[0];
        frames++;
    }
    fclose(f);
    printf("capture %d frames, start %d, peak %d, end %d, max step %d\n",frames,first,peak,prev,step);
    unsigned expected=25*(hz/100);
    if (frames<expected || frames>expected+hz/40 || peak!=4096) return 11;
    if (abs(first)>32 || prev!=0 || step>32) return 12;
    return 0;
}
int main(void) {
    int capture=getenv("AURORA_CAPTURE")!=NULL;
    if (access("/dev/snd/controlC0",F_OK)==0 || !getenv("ALSA_CONFIG_PATH")) return 77;
    for(int pass=0;pass<3;pass++) {
        unsigned hz=pass==0?48000:pass==1?44100:22050;
        unsigned ch=pass==2?1:2;
        snd_pcm_t *p=NULL;
        int err=snd_pcm_open(&p,"default",SND_PCM_STREAM_PLAYBACK,0);
        if(err<0) {fprintf(stderr,"%s\n",snd_strerror(err));return 1;}
        if (snd_pcm_set_params(p,SND_PCM_FORMAT_S16_LE,SND_PCM_ACCESS_RW_INTERLEAVED,ch,hz,1,64000)<0) return 2;
        int16_t data[960]={0};
        if (capture) {
            if (!access("/etc/alsa/aurora-test.raw",F_OK)) return 13;
            for (int i=0;i<960;i++) data[i]=4096;
        }
        double start=gettime();
        for(int i=0;i<(capture?40:60);i++){
            if(i==15) {FILE *f=fopen("/etc/alsa/aurora.play","w");if(!f)return 6;fclose(f);}
            if(i==40 && !capture && unlink("/etc/alsa/aurora.play"))return 7;
            if(snd_pcm_writei(p,data,hz/100)!=(int)hz/100)return 3;
        }
        double elapsed=gettime()-start;
        printf("%uHz %uch %.3fs\n",hz,ch,elapsed);
        if(elapsed<(capture ? .32 : .49) || elapsed>1.3)return 4;
        snd_pcm_close(p);
        if (capture && unlink("/etc/alsa/aurora.play")) return 7;
        if (capture) {
            int rc=verify_raw(hz);
            if (rc) return rc;
            if (unlink("/etc/alsa/aurora-test.raw")) return 14;
        }
    }
    return 0;
}
