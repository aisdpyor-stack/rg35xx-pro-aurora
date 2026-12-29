"""Low-memory foreground handoff after SDL_Quit. No shell command strings."""
import sys,subprocess,json
from pathlib import Path
import preferences

def launch(command,cwd,state,game_id):
    try:result=subprocess.run(command,cwd=cwd).returncode
    except OSError:return 42
    if result:return 42
    try:
        data=json.loads(state.read_text('utf8'))
        if data.get('history',True):
            ids=data.get('recent',[])
            data['recent']=[game_id]+[i for i in ids if i!=game_id][:39]
            preferences.save(state,data)
    except (OSError,ValueError,TypeError,AttributeError):
        print('Aurora: history unavailable',file=sys.stderr)
    return 0

if __name__=='__main__':
    sys.exit(launch(sys.argv[3:],sys.argv[2],Path(__file__).with_name('prefs.json'),int(sys.argv[1])))
