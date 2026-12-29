from pathlib import Path
from dataclasses import dataclass
import math
import os
import random
from array import array
os.environ.setdefault("SDL_WINDOWS_DPI_AWARENESS", "permonitorv2")
import pygame as pg

ROOT = Path(__file__).resolve().parent
SIZE = (900, 420)
FLOOR = 82
INK, PLUM, WHITE = "#170e21", "#39233e", "#fff1d6"
RED, GOLD, MINT = "#ff4964", "#ffbf75", "#a7f994"
WAVES = (3, 5, 7, 9)


def play(name):
    if name in sounds:
        sounds[name].play()


def make_sounds():
    if not pg.mixer.get_init():
        return {}
    rate = pg.mixer.get_init()[0]
    bank = {}
    for name, start, end, length in [
        ("cut", 820, 100, .10), ("dash", 160, 680, .12),
        ("hurt", 170, 36, .25), ("hit", 320, 60, .13),
        ("wave", 440, 880, .28), ("win", 520, 1040, .65)
    ]:
        samples = array("h")
        phase = 0
        for i in range(int(length * rate)):
            t = i / (length * rate)
            phase += math.tau * (start + (end-start)*t) / rate
            v = math.sin(phase)
            if name in ("cut", "hit", "dash"):
                v = .3*v + random.uniform(-.7, .7)
            samples.append(int(5200*v*(1-t)**2))
        bank[name] = pg.mixer.Sound(buffer=samples)
    return bank


@dataclass
class Foe:
    x: float
    hp: int = 2
    facing: int = -1
    windup: float = 0
    rest: float = 0
    flash: float = 0
    stride: float = 0
    walking: bool = False


class Arena:
    def __init__(self, mode="play"):
        self.mode = mode
        self.x, self.face, self.hp = 150, 1, 6
        self.wave = self.kills = 0
        self.t = self.swing = self.cool = self.safe = 0
        self.dash = self.recharge = self.shake = 0
        self.stride = 0
        self.walking = False
        self.attack_face = 1
        self.recovering = self.held_attack = False
        self.foes, self.sparks = [], []
        self.next_wave()

    def next_wave(self):
        self.wave += 1
        self.left = WAVES[self.wave-1]
        self.spawn = self.banner = 1.1
        self.hp = min(6, self.hp+1)
        if self.mode == "play":
            play("wave")

    def burst(self, x, color):
        for _ in range(14):
            self.sparks.append([x, FLOOR-16, random.uniform(-56,56),
                                random.uniform(-75,15), .32, color])

    def update(self, dt, move, attack, dodge):
        if self.mode == "title":
            self.t += dt
        if self.mode != "play":
            return
        self.t += dt
        self.held_attack = attack
        for attr in ("swing","cool","safe","dash","recharge","shake","banner","spawn"):
            setattr(self, attr, max(0, getattr(self, attr)-dt))
        for s in self.sparks:
            s[0] += s[2]*dt
            s[1] += s[3]*dt
            s[3] += 220*dt
            s[4] -= dt
        self.sparks = [s for s in self.sparks if s[4]>0]
        if not self.left and not self.foes:
            if self.wave == len(WAVES):
                self.mode = "won"
                play("win")
                return
            self.next_wave()
        if self.left and not self.spawn and len(self.foes)<self.wave+1:
            side = -1 if self.left%2 == 0 else 1
            if self.x<55 or self.x>245:
                side = 1 if self.x<150 else -1
            self.foes.append(Foe(310 if side==1 else -10, facing=-side))
            self.left -= 1
            self.spawn = 1.55-.19*self.wave
        if not self.dash:
            if move:
                self.face = move
            if dodge and not self.recharge:
                self.dash, self.recharge = .15, .85
                self.safe = max(self.safe, .24)
                self.swing = 0
                self.recovering = False
                play("dash")
        speed = 370*self.face if self.dash else 93*move
        before = self.x
        self.x = max(10, min(290, self.x + speed*dt))
        self.walking = self.x != before and not self.dash
        self.stride = self.stride + abs(self.x-before) if self.walking else 0
        if attack and not self.cool and not self.dash:
            self.attack_face = self.face
            self.recovering = True
            self.swing, self.cool = .15, .31
            play("cut")
            for f in self.foes[:]:
                if -7 <= (f.x-self.x)*self.face <= 37:
                    f.hp -= 1
                    f.flash, f.rest, f.windup = .10, .23, 0
                    f.x = max(9, min(291, f.x+9*self.face))
                    self.burst(f.x, GOLD)
                    self.shake = .06
                    play("hit")
                    if not f.hp:
                        self.foes.remove(f)
                        self.kills += 1
        for f in self.foes:
            f.walking = False
            f.flash = max(0, f.flash-dt)
            f.rest = max(0, f.rest-dt)
            dx = self.x-f.x
            if f.windup:
                f.windup = max(0, f.windup-dt)
                if not f.windup:
                    f.rest = .65
                    if -5 <= dx*f.facing <= 30 and not self.safe:
                        self.hp -= 1
                        self.safe, self.shake = .88, .16
                        self.burst(self.x, RED)
                        play("hurt")
                        if not self.hp:
                            self.mode = "lost"
                            return
            elif not f.rest:
                f.facing = 1 if dx>0 else -1
                if abs(dx)<=21:
                    f.windup = .60-.055*self.wave
                elif not any(0 < (other.x-f.x)*f.facing < 14 for other in self.foes):
                    distance = (29+7*self.wave)*dt
                    f.x += f.facing*distance
                    f.walking = True
                    f.stride += distance


def px(value):
    return round(value * zoom)


def point(x, y):
    return px(x), px(y)


def rect(target, color, bounds, width=0):
    x,y,w,h = bounds
    pg.draw.rect(target,color,(px(x),px(y),px(x+w)-px(x),px(y+h)-px(y)),
                 max(1,px(width)) if width else 0)


def label(msg, x, y, size=24, color=WHITE, shadow=False):
    font = fonts[size]
    glyph = font.render(msg, False, color)
    r = glyph.get_rect(center=point(x,y))
    if shadow:
        canvas.blit(font.render(msg, False, INK), r.move(point(3,3)))
    canvas.blit(glyph, r)


def load_poses(name, facing):
    sheet = pg.image.load(ROOT/(name+"-poses.png")).convert_alpha()
    if name == "hero":
        # Key out only the connected pale backdrop, preserving the silver blade.
        pale = pg.mask.from_threshold(sheet, (255,255,255,255), (66,66,66,255))
        outside = pale.connected_component((0,0))
        outside.to_surface(surface=sheet, setcolor=(0,0,0,0), unsetcolor=None)
    cell = sheet.width // 4
    # Each row shares a foot baseline. Never resize individual crouching poses.
    bases = (329,695,1054) if name=="hero" else (328,689,1052)
    side = 117 if name=="hero" else 123
    for index in range(12):
        row, col = divmod(index,4)
        frame = sheet.subsurface((col*cell,row*cell,cell,bases[row]-row*cell))
        sources[name,index] = (frame, facing, side, frame.height*side/cell)


def pose(fighter, time, elapsed=None):
    if elapsed is not None:
        if elapsed < .075:
            return 9
        if elapsed < .18:
            return 10
        return 11
    if fighter.walking:
        return 4 + int(fighter.stride / 8) % 4
    return int(time*4) % 4


def sprite(name, x, y, direction, flash=False, frame=None):
    pic = art[name, direction] if frame is None or classic_art else art[name,direction,frame]
    if flash:
        pic = pg.mask.from_surface(pic).to_surface(setcolor=WHITE, unsetcolor=(0,0,0,0))
    field.blit(pic, pic.get_rect(midbottom=point(x*3,y*3)))


def draw(g):
    canvas.fill(INK)
    field.blit(bg,(0,0))
    title = g.mode == "title"
    x = 50 if title else g.x
    enemies = [Foe(250)] if title else g.foes
    for pos in [x]+[f.x for f in enemies]:
        pg.draw.ellipse(field, "#352039", (*point(pos*3-36,FLOOR*3-5),*point(72,12)))
    for f in enemies:
        if f.windup:
            pg.draw.line(field, RED, point(f.x*3,FLOOR*3),point((f.x+30*f.facing)*3,FLOOR*3),max(1,px(6)))
            label_x = round(f.x*3)
            pg.draw.circle(field, INK, point(label_x,100), px(16))
            rect(field, GOLD,(label_x-3,90,6,12))
            rect(field, GOLD,(label_x-3,105,6,5))
        elapsed = .65-f.rest if f.rest>.34 else None
        frame = 8 if f.windup else pose(f,g.t+f.x*.01,elapsed)
        y = FLOOR + int(math.sin(g.t*12+f.x)) if classic_art else FLOOR
        sprite("enemy", f.x, y, f.facing, f.flash, frame)
        if f.hp==1:
            rect(field,RED,(f.x*3-9,122,18,4))
        if f.rest>.49:
            sprite("slice", f.x+17*f.facing, FLOOR-4, f.facing)
    if g.dash:
        for i in range(6):
            y = (FLOOR-5-i*4)*3
            pg.draw.line(field,MINT,point(x*3,y),point((x-(12+i*3)*g.face)*3,y),max(1,px(3)))
    direction = g.attack_face if g.swing and not classic_art else g.face
    elapsed = .31-g.cool if g.cool and g.recovering else None
    preparing = g.held_attack and not g.dash and 0 < g.cool < .075
    frame = 8 if preparing else pose(g,g.t,elapsed)
    y = FLOOR + int(math.sin(g.t*12)) if classic_art else FLOOR
    sprite("hero", x, y, direction, g.safe and int(g.safe*14)%2, frame)
    if g.swing:
        sprite("slice", x+22*direction, FLOOR-1, direction)
    for spark_x,spark_y,_,_,_,color in g.sparks:
        rect(field,color,(spark_x*3,spark_y*3,6,6))
    offset = random.randint(-4,4) if g.shake else 0
    canvas.blit(field,point(offset,60))
    label("LIFE",48,30)
    for i in range(6):
        rect(canvas, MINT if i<g.hp else PLUM,(85+20*i,21,16,17))
    label(f"WAVE   {g.wave} / {len(WAVES)}",450,30,30,GOLD)
    label("DASH",726,30)
    rect(canvas,PLUM,(768,24,108,12))
    rect(canvas,MINT if not g.recharge else GOLD,(768,24,108*(1-g.recharge/.85),12))
    if g.mode!="play":
        headline, prompt = {
            "title": ("DUSK BLADE", "ENTER   /   START"),
            "paused": ("PAUSED", "P   /   RESUME"),
            "won": ("VICTORY", "ENTER   /   PLAY AGAIN"),
            "lost": ("FALLEN", "ENTER   /   RETRY")
        }[g.mode]
        rect(canvas, INK,(222,122,456,139))
        rect(canvas, GOLD,(228,128,444,127),2)
        label(headline,450,177,72,GOLD)
        label(prompt,450,226,30)
    elif g.banner:
        label(f"WAVE {g.wave}",450,134,48,WHITE,True)
    else:
        label(f"{g.kills:02} DOWN",450,87,24,WHITE,True)
    label("A D  /  MOVE       SPACE  /  SLASH       SHIFT  /  DASH       P  /  PAUSE       V  /  ART",450,391)


def load_art(classic):
    global backdrop, sources, FLOOR, classic_art
    classic_art = classic
    FLOOR = 82 if classic else 76
    backdrop = pg.image.load(ROOT/("bg.png" if classic else "arena.png")).convert()
    sources = {}
    if not classic:
        atlas = pg.image.load(ROOT/"sprites.png").convert_alpha()
        width = atlas.width//3
    for i, (name, facing) in enumerate((("hero",1),("enemy",-1),("slice",1))):
        if not classic and name != "slice":
            load_poses(name,facing)
            continue
        if classic:
            pic = pg.image.load(ROOT/(name+".png")).convert_alpha()
            pic = pic.subsurface(pic.get_bounding_rect())
            size = (75,93) if name=="slice" else (pic.width*3,pic.height*3)
        else:
            pic = atlas.subsurface((i*width,0,width,atlas.height))
            pic = pic.subsurface(pic.get_bounding_rect(min_alpha=90))
            height = (96,105,101)[i]
            size = (round(pic.width*height/pic.height),height)
        sources[name,None] = (pic,facing,*size)
    resize(pg.display.get_surface())
    pg.display.set_icon(art["hero",1])


def resize(screen):
    global zoom, canvas, field, fonts, bg, art, viewport, window_size
    window_size = screen.get_size()
    zoom = max(.05,min(screen.width/SIZE[0],screen.height/SIZE[1]))
    canvas = pg.Surface(point(*SIZE))
    viewport = canvas.get_rect(center=screen.get_rect().center)
    field = pg.Surface(point(900,300))
    fonts = {n: pg.font.Font(None,max(1,px(n))) for n in (24,30,48,72)}
    # Always sample the original textures, including after repeated resizes.
    bg = pg.transform.scale(backdrop, field.get_size())
    art = {}
    for (name,index),(source,facing,w,h) in sources.items():
        pic = pg.transform.scale(source,point(w,h))
        suffix = () if index is None else (index,)
        art[(name,facing)+suffix] = pic
        art[(name,-facing)+suffix] = pg.transform.flip(pic,True,False)
    if not classic_art:
        art["hero",1] = art["hero",1,0]


def main():
    global sounds
    pg.mixer.pre_init(44100,-16,1,512)
    pg.init()
    desktop_w, desktop_h = pg.display.get_desktop_sizes()[0]
    initial_zoom = min(2, .8*desktop_w/SIZE[0], .8*desktop_h/SIZE[1])
    initial_size = tuple(round(n*initial_zoom) for n in SIZE)
    screen = pg.display.set_mode(initial_size, pg.RESIZABLE)
    pg.display.set_caption("Dusk Blade")
    sounds = make_sounds()
    classic = False
    load_art(classic)
    clock = pg.time.Clock()
    g = Arena("title")
    while True:
        dt = min(.04,clock.tick(60)/1000)
        dodge = attack = False
        for e in pg.event.get():
            if e.type == pg.QUIT or (e.type==pg.KEYDOWN and e.key==pg.K_ESCAPE):
                pg.quit()
                return
            if e.type==pg.WINDOWFOCUSLOST and g.mode=="play":
                g.mode="paused"
            if e.type==pg.KEYDOWN:
                if e.key==pg.K_v:
                    classic = not classic
                    load_art(classic)
                if e.key==pg.K_RETURN and g.mode in ("title","won","lost"):
                    g = Arena()
                if e.key==pg.K_p and g.mode in ("play","paused"):
                    g.mode = "paused" if g.mode=="play" else "play"
                dodge |= e.key in (pg.K_LSHIFT,pg.K_RSHIFT)
                attack |= e.key==pg.K_SPACE
        keys = pg.key.get_pressed()
        move = int(keys[pg.K_d] or keys[pg.K_RIGHT])-int(keys[pg.K_a] or keys[pg.K_LEFT])
        g.update(dt,move,attack or keys[pg.K_SPACE],dodge)
        if screen.get_size() != window_size:
            resize(screen)
        draw(g)
        screen.fill(INK)
        screen.blit(canvas,viewport)
        pg.display.flip()


sounds = {}
if __name__ == "__main__":
    main()
