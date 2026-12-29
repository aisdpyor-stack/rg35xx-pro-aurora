"""Synthetic test fixtures. No player catalogue or games are needed."""
def catalogue(count=15):
    systems='GBA FC SFC NDS PS PSP GB GBC N64 MD MSX DOS PICO PORTS EASYRPG FBNEO'.split()
    genres='冒险 动作 角色扮演 益智 竞速 音乐 休闲 策略 体育'.split()
    titles='云海列车 星港信使 月光邮局 雨后森林 跃过群山 夏夜乐队 风筝小镇 雪原棋局 海岸球场 远方灯塔 飞鸟来信 星河漫游 林间小路 纸船远航 萤火入梦'.split()
    def row(i):
        title=titles[i] if i<len(titles) else '星野探航' if i==329 else f'样例 {i:03d}'
        key=systems[i%len(systems)]
        desc='沿着云端的铁轨，穿过山谷和海岸，把最后一封信送到远方。' if not i else '这是用于展示中文排版和手柄导航的虚构条目。'
        search=title+(' xingye xy15 xyth' if i==329 else ' yunhai lieche yhlc' if i==0 else '')
        return dict(i=i,t=title,s=search,d=desc,g=genres[i%len(genres)],k=key,
                    p=f'Roms/{key}/demo-{i}.example',c='example_libretro.so',released='示例',
                    story=desc+'可用方向键移动。按 B 返回。',alt=[])
    rows=[row(i if i<247 else i+11) for i in range(count)]
    if count>100:
        for n in range(11):rows[100+n]['alt']=[row(247+n)]
    return [list(range(min(count,15))),rows]
