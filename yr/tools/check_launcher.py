"""Check mouse positioning and the launcher without taking the system pointer."""
import os
os.environ['SDL_AUDIODRIVER']='dummy'
os.environ['SDL_VIDEODRIVER']='dummy'
import pygame as pg
import emulate
# Exercise the actual controller port, including platforms that send
# absolute coordinates but zero relative motion. Never write emulator RAM.
mouse=emulate.MousePackets()
size=(1024,896)
def motion(x,y):
    return pg.event.Event(pg.MOUSEMOTION,pos=(4*x+3,4*y+3),rel=(0,0))
def button(kind,x,y):
    return pg.event.Event(kind,button=1,pos=(4*x,4*y))

game=emulate.Emulator()
try:
    def pos():
        return game.read("cursorX"),game.read("cursorY")
    def poll(*events):
        packet=mouse.feed(events,pg,size,pos())
        assert all(abs(packet[k])<=127 for k in (0,1))
        game.run(1,packet)
        return packet
    for x,y in ((0,0),(255,223),(0,223),(255,0),(175,112),(176,112),(3,111),(80,116)):
        poll(motion(x,y))
        for _ in range(2):poll()
        assert pos()==(x,y),(pos(),x,y)
    # Rapid click during a long sweep. Motion after release must not
    # shift either endpoint, even if all events arrived at once.
    packet=poll(button(pg.MOUSEBUTTONDOWN,244,214),
                button(pg.MOUSEBUTTONUP,242,214),motion(225,200))
    assert not packet[2]
    assert poll()[2] and pos()==(244,214)
    assert not poll()[2] and pos()==(242,214)
    poll()
    assert pos()==(225,200)
    assert poll(button(pg.MOUSEBUTTONDOWN,200,200))[2]
    assert poll(pg.event.Event(pg.WINDOWFOCUSLOST))=={0:0,1:0,2:0,3:0}
    poll(motion(115,75))
    assert pos()==(200,200)
    poll(pg.event.Event(pg.WINDOWFOCUSGAINED),motion(115,75))
    assert pos()==(115,75)
    hotkey=pg.event.Event(pg.KEYDOWN,key=pg.K_p)
    assert not mouse.feed([hotkey],pg,size,pos(),playing=False)[2]
    packet=poll(hotkey)
    assert packet[2] and packet[3]
    poll()
    for _ in range(32):poll()
    assert game.read("_selected",4)&255 and game.read("_selected",3)>>8
    assert pos()==(115,75)
finally:
    game.close()

orig=pg.event.get
def events():
    events.n+=1
    if events.n>10:
        assert pg.display.get_surface().get_at((550,480))[:3]!=(0,0,0)
        return [pg.event.Event(pg.QUIT)]
    return orig()
events.n=0
pg.event.get=events
emulate.play()
print('Launcher smoke test passed')
