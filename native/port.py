"""Build the stock target from unedited MustardOS sources. 1-based, inclusive."""
from pathlib import Path
import hashlib,zipfile,re

root=Path(__file__).resolve().parent
up=root/'upstream'
# Delete platform services absent on stock. Replacements run at the same
# point in mux_input_task. No Python event pump, second clock or preview player.
task={
 (2011,2011):'',
 (2018,2020):'    board_open();',
 (2024,2030):'',
 (2033,2034):'        if (!before_wait()) break;',
 (2042,2049):'        const mux_timer_t *refresh = motion_timer;',
 (2055,2055):'        if (!driver.wait(&ev, timeout)) { ev.type = SDL_EVENT_USER; batch=-1; }',
 (2061,2061):'            dispatch_input_event(&ev, opts);',
 (2063,2063):'        } while (!stop_flag && batch < BUDGET && driver.poll(&ev));',
 (2067,2067):'        mux_run_timers();',
 (2073,2100):'',
 (2138,2139):'    board_close();',
}
files={
 'types.inc':('common/platform/input.h',[(7,103),(107,178),(281,281)],{}),
 'button.inc':('common/platform/input.c',[(25,25),(33,43),(46,75),(136,141),(466,468),
      (475,480),(716,725),(755,769),(781,785),(789,789),(859,906),(988,1004),(2146,2151),
      (1313,1349),(1357,1686),(1707,1711),(1726,1735)],{
      (467,467):'''    if (!suppress_until_tick) return 0;
    if (!MU_TICKS_PASSED(mux_clock(), suppress_until_tick)) return 1;
    suppress_until_tick = 0;
    return 0;''',
      (760,760):'', (999,1001):'', (2148,2148):'', (1420,1426):'', (1431,1435):''}),
 'task.inc':('common/platform/input.c',[(2000,2140)],task),
 'noise.inc':('input/devices/h700/h700.c',[(31,31),(122,126)],{}),
 'modal_types.inc':('common/ui/modal.h',[(6,None)],{}),
 'modal.inc':('common/ui/modal.c',[(5,None)],{(28,28):''}),
 'perf.inc':('common/runtime/perf.c',[(14,137)],{
      (33,33):'    return (double) (driver.counter() - start) * ticks_to_ms;',
      (85,85):'    ticks_to_ms = 1000.0 / (double) driver.frequency();',
      (108,108):'    return enabled ? driver.counter() : 0;'}),
 'grid.inc':('common/ui/grid.c',[(23,23),(27,57)],{}),
 'list.inc':('common/ui/nav/list_nav.c',[(27,34)],{}),
 'row.inc':('common/ui/nav/grid_nav.c',[(109,130)],{(120,120):'    const int row_index = current_item_index / grid_info.column_count;'}),
 # Borrow the sampled strings for this call. Stock has no calibrated voltage
 # table or muOS battery daemon. Keep capacity, counter/full and unknown.
 'battery.inc':('common/platform/battery.c',[(34,47),(68,78),(80,88),(197,206),
       (208,221),(224,239),(242,257),(261,261),(360,391),(393,402),
       (452,456),(461,464),(491,538),(552,555),(565,575),(599,603),(619,625)],{
       (209,210):'    {\n        const char *status = gauge_status;',
       (215,215):'',(220,221):'    return 0;\n}',
       (363,363):'    const char *text = capacity_path;',
       (365,365):'',(377,377):'',
       (382,382):'    if (!percent || counter < 0 || total <= 0 || total > INT64_MAX/101 || counter > total) return 0;',
       (384,385):'    const unsigned long long charge = counter, full = total;',
       (456,456):'        return 1;',
       (554,554):'    const int mv = 0;'}),
 'gpu.inc':('mux/src/gpu.c',[(1,None)],{(1,1):''}),
 'lookup.inc':('common/content/lookup.c',[(1,None)],{(4,4):''}),
 'worker.inc':('common/ui/image.c',[(1,7),(9,11),(31,454)],{
   (46,46):'    size_t bytes; int width,height;',
   (224,224):'    SDL_Surface *loaded = load_cover(job->path,job->tw);',
   (234,236):'''    SDL_Surface *surface=loaded;
    if (!surface) return NULL;
    const image_job_t *original=job;
    image_job_t fitted=*job;
    if (surface->w>surface->h) fitted.th=MUX_MAX(1,job->tw*surface->h/surface->w);
    else fitted.tw=MUX_MAX(1,job->th*surface->w/surface->h);
    job=&fitted;''',
   (287,287):'''    buffer->width=job->tw; buffer->height=job->th;
    job=original;''',
   (341,344):'''        const uint32_t start=mux_clock();
        image_buffer_t *buffer = image_scale_bgra(&job);
        const double work_ms = mux_clock_since(start);''',
   (398,398):'',
   (403,427):'''        deliver((int)(intptr_t)mux_get_data(result.job.item), result.buffer);
        image_buffer_release(result.buffer);'''}),
 'scan.inc':('module/muxnetscan.c',[(6,10),(60,106)],{
   (67,69):'''    const int file_ready = scan_ready;
    const int elapsed = (int)(mux_clock_since((uint32_t)scan_start)/1000u);''',
   (78,83):'    scan_result=file_ready ? 1 : -1;',
   (87,89):'    scan_start=mux_clock();',
   (92,95):'    scan_poll_timer=mux_timer_new(100,net_scan_poll_task,NULL);',
   (105,105):''}),
 'network.inc':('module/muxnetprofile.c',[(17,17),(24,29),(34,36),(47,50),(370,416),(418,516),(720,724)],{
   (375,393):'',
   (395,395):'',
   (397,405):'',
   (410,410):'',(414,414):'',
   (421,473):'',(482,482):'',(494,494):'',(515,515):'',
   (723,723):'        outer_space=1;'}),
 'blink.inc':('common/runtime/init.c',[(418,425),(428,466)],{
     (443,446):''}),
 # Stock uses muX paint directly, without the muOS layer/3D compositor.
 'item.c':('mux/src/item.c',[(1,None)],{
      (478,481):'',(483,483):'    .size = sizeof(mux_item_t), .width = DEFAULT_SIDE, .height = DEFAULT_SIDE'}),
 'look.c':('mux/src/look.c',[(1,None)],{}),
 'layout.c':('mux/src/layout.c',[(1,None)],{}),
 'screen.c':('mux/src/screen.c',[(1,175)],{
      (1,1):'''#include "core.h"
#include <mux/mux_sdl.h>
static const mux_display_t canvas = {.width=640,.height=480};
static const mux_display_t *gpu_display = &canvas;'''}),
 'shape.c':('mux/src/shape.c',[(1,None)],{}),
 'font.inc':('mux/src/font.c',[(1,None)],{
     (9,10):'#include <harfbuzz/hb.h>\n#define HB_OT_H_IN\n#include <harfbuzz/hb-ot-font.h>\n#undef HB_OT_H_IN\n#include "bindings.inc"',
     (255,255):'    if (vector->face) return true; if (!have_fonts) return false;',
     (391,391):'    if (have_fonts) open_shaper(vector);'}),
 'picture.inc':('mux/src/picture.c',[(1,None)],{}),
 'paint.inc':('mux/src/paint.c',[(1,13),(35,425),(564,701)],{
     (106,106):'    if (!tile) return; const mux_px_t right = area->right - mux_rect_width(&tile->rect) + 1;'}),
 'keys.inc':('mux/src/keys.c',[(1,None)],{(51,77):'',(101,102):''}),
 'field.c':('mux/src/field.c',[(1,None)],{(74,74):'',(94,104):'',(128,128):''}),
 'text.inc':('mux/src/text.c',[(1,None)],{(156,200):'',(233,234):'',(255,264):''}),
 'option.c':('mux/src/option.c',[(1,None)],{(76,98):'',(119,120):'',(155,162):''}),

 'osk.inc':('common/ui/osk.c',[(13,13),(35,35),(50,51),(82,148),(703,853)],{
      (778,778):'',(795,795):'',(812,812):'',(834,834):''}),
 'spatial.inc':('common/ui/nav/grid_nav.c',[(12,69)],{}),
}

# libsdl-org/SDL_image abcf63aa71b4e3ac32120fa9870a6500ddcdcc89.
# Keep the upstream RWops reader, error recovery and scanline loop, but
# decode to native BGRA and scale small thumbnails in libjpeg-turbo.
jpeg_port=('IMG_jpg.c',[(1,23),(26,27),(53,86),(88,138),(205,423)],{
 (341,341):'static SDL_Surface *IMG_LoadJPG_RW(SDL_RWops *src,int side)',
 (344,344):'    struct jpeg_decompress_struct cinfo = {0};',
 (355,355):'    if (!lib.loaded) {',
 (381,403):'''    if (!raster_fits(cinfo.image_width,cinfo.image_height) || cinfo.num_components==4) {
        lib.jpeg_destroy_decompress(&cinfo);
        return NULL;
    }
    cinfo.out_color_space = JCS_EXT_BGRA;
    cinfo.quantize_colors = FALSE;
    unsigned extent = MUX_MAX(cinfo.image_width,cinfo.image_height);
    cinfo.scale_num = 1;
    cinfo.scale_denom = extent >= side*6 ? 4 : extent >= side*3 ? 2 : 1;
    lib.jpeg_calc_output_dimensions(&cinfo);
    surface = SDL_CreateRGBSurfaceWithFormat(0,cinfo.output_width,cinfo.output_height,32,SDL_PIXELFORMAT_BGRA32);''',
 (413,413):'''    if (!lib.jpeg_start_decompress(&cinfo) || cinfo.output_components!=4 ||
        cinfo.output_height!=surface->h || cinfo.output_width!=surface->w) longjmp(jerr.escape,1);''',
 (417,417):'        if (!lib.jpeg_read_scanlines(&cinfo, rowptr, 1)) longjmp(jerr.escape,1);'})

def render(file,ranges,changes):
    lines=(up/file).read_text('utf8').splitlines()
    for (start,end),text in changes.items():
        lines[start-1:end]=[text]+[None]*(end-start)
    return ''.join('#line %d "%s"\n'%(a,file)+''.join(line+'\n' for line in lines[a-1:b] if line is not None) for a,b in ranges)

def generate(tmp):
    jpg=root/'jpeg-headers.zip'
    if hashlib.sha256(jpg.read_bytes()).hexdigest()!='f482cf59c75e2f1a63d79d64e10ff62fcde98ea49ba2e4c30aaebcd0738154e3':
        raise ValueError(jpg)
    with zipfile.ZipFile(jpg) as z:z.extractall(tmp)
    if hashlib.sha256((up/'IMG_jpg.c').read_bytes()).hexdigest()!='dbcdf251bd67d8c6504319f09f58f42610cb15a9016e5781fb3e654a5ad31d72':
        raise ValueError('SDL_image JPEG source')
    (tmp/'jpeg.inc').write_text('// Modified for Aurora. See native/port.py.\n'+render(*jpeg_port),'utf8')
    headers=root/'font-headers.zip'
    if hashlib.sha256(headers.read_bytes()).hexdigest()!='ec8e8a105dfcd4c74bae78822ce937aeda9c3e7ec8dd132b94cdf8bad547ace2':
        raise ValueError(headers)
    with zipfile.ZipFile(headers) as z:z.extractall(tmp)
    # Bind only the symbols used in the pinned file, using the stock ABI.
    names=sorted(set(re.findall(r'\b(?:FT_(?!HAS_)\w*|hb_\w+)\(', (up/'mux/src/font.c').read_text('utf8'))))
    names=[n[:-1] for n in names]
    parts=['static int have_fonts;']
    for name in names:
        parts+=['static __typeof__(&%s) sym_%s;'%(name,name),'#define %s sym_%s'%(name,name)]
    parts+=['API int bind_fonts(void *ft,void *hb) {','  if(have_fonts) return 1;']
    for name in names:
        parts.append('  if (!(sym_%s = resolve(%s, "%s"))) return 0;'%(name,'ft' if name.startswith('FT_') else 'hb',name))
    parts+=['  return have_fonts=1;','}']
    (tmp/'bindings.inc').write_text('\n'.join(parts)+'\n','utf8')
    zip_path=root/'SDL2-headers.zip'
    if hashlib.sha256(zip_path.read_bytes()).hexdigest()!='25739c1d477c15e9daffe8ee2376e9eedb95739128a035a980c1105f24d7c4b8':
        raise ValueError(zip_path)
    with zipfile.ZipFile(zip_path) as z:z.extractall(tmp)
    for dest,args in files.items():(tmp/dest).write_text(render(*args),'utf8')

# H700 session, compiled separately so games need neither SDL nor a renderer.
def runtime(tmp):
    hot='module/muhotkey.c'
    sections=[
      ('module/muaudio.c',[(1,16),(28,28),(32,33),(38,38),(42,42),(72,147),(171,205)],{
          (109,109):'    return !strcmp(level+1,"hi") ? 1 : !strcmp(level+1,"lo") ? 0 : -1;'}),
      ('module/mubattery.c',[(18,18),(21,21),(28,31),(116,133)],{
          (118,118):'                    && battery_get_capacity() <= threshold;',
          (132,132):''}),
      (hot,[(39,39),(164,164),(167,171),(180,181),(461,512),(547,640)],{
          (462,475):'',(489,489):'',(507,507):'',
          (567,567):'    menu=raw_key_down(keys,312); used=menu;',
          (589,589):'',
          (599,599):'''        if (dropped) {
            if (ev.type==EV_SYN && ev.code==SYN_REPORT) {
                dropped=0;
                raw_volume_resync();
            }
            continue;
        }
        if (ev.type != EV_KEY) continue;
        if (ev.time.tv_sec && (int32_t)(mux_input_tick() -
            (uint32_t)(ev.time.tv_sec*1000ULL + ev.time.tv_usec/1000)) > 300) {
            raw_vol_up_pressed=raw_vol_down_pressed=menu=used=0;
            raw_vol_up_next_repeat=raw_vol_down_next_repeat=0;
            continue;
        }
        if (ev.code==312) {
            if (ev.value==1) {menu=1;used=0;}
            if (!ev.value) {
                if (menu && !used && enabled && count<64) commands[count++]=3;
                menu=used=0;
            }
            continue;
        }''',
          (621,621):'            if (!*pressed) raw_volume_set(type, 1, pressed, next_repeat);',
          (633,633):'            if (*next_repeat) *pressed = 1;',
          (639,639):''})]
    (tmp/'runtime.inc').write_text(''.join(render(*s) for s in sections),'utf8')
    (tmp/'repeat.inc').write_text(render(hot,[(865,878)],{}).replace(
        'global_tick >= raw_vol_up_next_repeat','(int32_t)(global_tick - raw_vol_up_next_repeat) >= 0').replace(
        'global_tick >= raw_vol_down_next_repeat','(int32_t)(global_tick - raw_vol_down_next_repeat) >= 0'),'utf8')
