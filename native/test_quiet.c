// SPDX-License-Identifier: GPL-3.0-only
// Software-only integration probe. Both the slave and the optional output must be null.
#include <alsa/asoundlib.h>
#include <time.h>
#include <unistd.h>
#include <assert.h>
static double gettime(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC,&t);
    return t.tv_sec+t.tv_nsec*1e-9;
}
int main(void) {
    if (access("/dev/snd/controlC0",F_OK)==0 || !getenv("ALSA_CONFIG_PATH")) return 77;
    for(int pass=0;pass<3;pass++) {
        unsigned hz=pass==0?48000:pass==1?44100:22050;
        unsigned ch=pass==2?1:2;
        snd_pcm_t *p=NULL;
        int err=snd_pcm_open(&p,"default",SND_PCM_STREAM_PLAYBACK,0);
        if(err<0) {fprintf(stderr,"%s\n",snd_strerror(err));return 1;}
        if (snd_pcm_set_params(p,SND_PCM_FORMAT_S16_LE,SND_PCM_ACCESS_RW_INTERLEAVED,ch,hz,1,64000)<0) return 2;
        int16_t data[960]={0};
        double start=gettime();
        for(int i=0;i<60;i++){
            if(i==15) {FILE *f=fopen("/etc/alsa/aurora.play","w");if(!f)return 6;fclose(f);}
            if(i==40 && unlink("/etc/alsa/aurora.play"))return 7;
            if(snd_pcm_writei(p,data,hz/100)!=(int)hz/100)return 3;
        }
        double elapsed=gettime()-start;
        printf("%uHz %uch %.3fs\n",hz,ch,elapsed);
        if(elapsed<.49 || elapsed>1.3)return 4;
        snd_pcm_close(p);
    }
    return 0;
}
