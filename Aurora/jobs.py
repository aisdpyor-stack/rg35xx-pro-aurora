"""One outstanding result per slow service. Only the SDL thread applies it."""
from queue import Queue,Empty
from threading import Thread

class Job:
    def __init__(self):
        self.busy=False
        self.result=Queue(1)

    def start(self,fn,*args,writing=False):
        if self.busy:return
        self.busy=True
        def run():
            try:value=fn(*args)
            except Exception as exc:value=exc
            self.result.put(value)
        self.thread=Thread(target=run,daemon=not writing)
        self.thread.start()

    def join(self):
        self.thread.join()
        return self.take()

    def take(self):
        try:value=self.result.get_nowait()
        except Empty:return
        self.busy=False
        return value
