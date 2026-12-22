"""Retoques a las piezas ya recortadas (escenarios/piezas/*.png), sin necesitar las hojas de referencias/.

    python retoques.py        # retoca, rearma piezas.png + piezas.json y repinta las capas que cambian
    python datos.py           # después, siempre

  - LIMPIAR: quita la sombra sucia que traían pintada debajo (se veían despegadas del piso) y deja la base al ras;
  - arreglos sueltos: el Clorox estaba transparente por arriba, la rueda y las asas tenían el blanco de la hoja;
  - REDIBUJAR: lo que venía en diagonal o mal recortado se dibuja aquí de frente o de lado, con la base plana;
  - saltamontes: el salto y el aplastado salen del mismo dibujo del parado, así no cambia de color.
Se puede correr varias veces: da siempre lo mismo.
"""
import json, os, random
from collections import deque
import numpy as np
from PIL import Image
from pinta import Layer, bevel, cylinder, C
from pixel import shade
from objetos_lado import bandas
from muebles import obj, terminar, veta, cama, inodoro, CONTORNO, MADERA, MAD_L, MAD_D

AQUI = os.path.dirname(os.path.abspath(__file__))
ESC = os.path.join(AQUI, '..', 'escenarios')
PZ = os.path.join(ESC, 'piezas')


def abrir(n):
    return Image.open(os.path.join(PZ, n + '.png')).convert('RGBA')


def limpio(im):
    """Alfa de todo o nada y recortado a lo pintado."""
    a = np.array(im)
    a[a[:, :, 3] < 128] = 0
    im = Image.fromarray(a)
    return im.crop(im.getbbox())


def contornear(im, solo_claros=False):
    """Contorno de 1 px por fuera; con solo_claros, nada más donde la orilla no es ya oscura."""
    p = Image.new('RGBA', (im.width + 2, im.height + 2))
    p.paste(im, (1, 1))
    a = np.array(p); b = a.copy()
    h, w = a.shape[:2]
    for y in range(h):
        for x in range(w):
            if a[y, x, 3]:
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                i, j = x + dx, y + dy
                if 0 <= i < w and 0 <= j < h and a[j, i, 3] and (not solo_claros or a[j, i, :3].mean() > 48):
                    b[y, x] = CONTORNO
                    break
    return limpio(Image.fromarray(b))


# ================================================================ limpieza
LIMPIAR = ['gallo_pinto', 'hierbas', 'olla', 'salero', 'tarrina', 'taza_cr', 'tortillas']


def sin_sombra(im):
    """Borra, entrando desde afuera, el contorno y el gris verdoso de la sombra (solo en la mitad de abajo)."""
    a = np.array(limpio(im)).astype(int)
    h, w = a.shape[:2]
    y0 = int(h * 0.5)

    def sombra(x, y):
        c = a[y, x]
        if not c[3]:
            return True
        r = tuple(c[:3])
        if r == CONTORNO[:3]:
            return True
        return max(r) - min(r) <= 60 and 50 < sum(r) / 3 < 135 and r[0] - r[2] < 60 and r[0] - r[1] < 40
    visto, cola = set(), deque()
    for x in range(-1, w + 1):
        cola.append((x, h))
    for y in range(y0, h):
        cola.extend([(-1, y), (w, y)])
    while cola:
        x, y = cola.popleft()
        for i, j in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= i < w and y0 <= j < h and (i, j) not in visto and sombra(i, j):
                visto.add((i, j)); cola.append((i, j))
    for x, y in visto:
        a[y, x] = 0
    return contornear(limpio(Image.fromarray(a.astype(np.uint8))), True)


def agujeros(im, minimo=3):
    """Vuelve transparente el blanco de la hoja que quedó encerrado (asas, rayos de la rueda)."""
    a = np.array(im).astype(int)
    m = (a[:, :, 3] > 0) & (a[:, :, :3].min(axis=2) > 205) & (a[:, :, :3].max(axis=2) - a[:, :, :3].min(axis=2) < 26)
    a[m] = 0
    return Image.fromarray(a.astype(np.uint8))


def clorox():
    im = limpio(abrir('clorox'))
    a = np.array(im)
    h, w = a.shape[:2]
    fuera, cola = set(), deque([(-1, -1)])
    while cola:                                            # lo de afuera; lo transparente que no se alcanza es la botella
        x, y = cola.popleft()
        for i, j in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if -1 <= i <= w and -1 <= j <= h and (i, j) not in fuera and not (0 <= i < w and 0 <= j < h and a[j, i, 3]):
                fuera.add((i, j)); cola.append((i, j))
    for y in range(h):
        xs = [x for x in range(w) if (x, y) not in fuera]
        for x in xs:
            if a[y, x, 3] == 0:
                t = (x - xs[0]) / max(1, xs[-1] - xs[0])
                a[y, x] = C('#ffffff' if t < 0.3 else '#eef2f6' if t < 0.72 else '#cdd6e0')
    return Image.fromarray(a)


# ================================================================ saltamontes (del parado salen los otros dos)
def saltamontes():
    p = limpio(abrir('salta1'))
    a = np.array(p)
    # cuerpo sin patas ni la pata grande doblada
    B = Image.new('RGBA', (54, 30))
    c = a.copy()
    c[18:, :] = 0
    for x in range(0, 19):
        c[:11 if x > 4 else 12, x] = 0
    c[a.shape[0] - 6:, :] = 0
    ox, oy = 12, 3
    B.paste(Image.fromarray(c), (ox, oy))
    L = Layer(54, 30, wrap=False)
    luz, med, osc = '#ac9160', '#806747', '#533d29'

    def pata(pts, grosor, col):
        L.line(pts, CONTORNO, grosor + 2); L.line(pts, col, grosor)
    # ala abierta, detrás del cuerpo
    L.poly([(35, 14), (30, 5), (17, 0), (8, 2), (18, 13)], CONTORNO)
    L.poly([(33, 13), (29, 6), (17, 1), (10, 3), (19, 13)], '#c9b184')
    for q in ((16, 2), (22, 3), (27, 6)):
        L.line([(31, 13), q], '#94794f')
    L.im.alpha_composite(B)
    pata([(28, 19), (18, 23)], 3, med); L.line([(28, 18), (18, 22)], luz)     # muslo estirado hacia atrás
    pata([(18, 23), (7, 27)], 1, med); pata([(7, 27), (3, 26)], 1, osc)        # canilla y pie
    pata([(33, 20), (29, 24)], 1, osc)                                         # las otras, recogidas
    pata([(41, 19), (45, 22), (42, 25)], 1, med)
    salto = limpio(L.im)
    # aplastado: el mismo, chato y con las patas para los lados
    q = p.resize((44, 12), Image.NEAREST)
    q = contornear(limpio(q), True)
    return salto, q


# ================================================================ redibujados
def libros():
    """Cuatro libros acostados, vistos por el lomo o por las hojas."""
    L = obj(46, 46)
    for x0, x1, y0, col, lomo in ((2, 41, 0, '#3f8f4a', 0), (5, 44, 11, '#c23a3a', 1), (1, 40, 23, '#3560b0', 0), (0, 45, 35, '#8a5a9a', 1)):
        y1 = y0 + 10
        bevel(L, x0, y0, x1, y1, col, 1.25, 0.68)
        if lomo:                                           # lomo con sus rayitas doradas y el título
            for x in (x0 + 5, x0 + 7, x1 - 7, x1 - 5):
                L.rect(x, y0 + 1, x, y1 - 1, '#e6c26a')
            L.rect(x0 + 13, y0 + 5, x1 - 14, y0 + 5, '#f3e3b0')
        else:                                              # las hojas
            L.rect(x0 + 4, y0 + 2, x1, y1 - 2, '#f4ecd8')
            for y in range(y0 + 4, y1 - 2, 2):
                L.rect(x0 + 5, y, x1, y, '#d8cbb0')
        L.rect(x0, y1, x1, y1, shade(C(col), 0.5))
    return terminar(L)


def silla(col):
    """Silla plástica de patio, de frente."""
    def f():
        L = obj(38, 46)
        b = C(col); cl, os_, ne = shade(b, 1.3), shade(b, 0.72), shade(b, 0.5)
        L.rect(7, 26, 10, 40, ne); L.rect(27, 26, 30, 40, ne)         # patas de atrás
        L.rect(6, 1, 31, 25, b); L.rect(8, 0, 29, 0, cl); L.rect(6, 1, 31, 1, cl)
        for x in range(10, 28, 4):                                    # rejillas del respaldo
            L.rect(x, 5, x + 1, 19, ne)
        L.rect(6, 2, 6, 25, cl); L.rect(31, 2, 31, 25, os_)
        for x in (1, 32):                                             # brazos
            L.rect(x, 14, x + 4, 17, b); L.rect(x, 14, x + 4, 14, cl)
            L.rect(x + 1, 18, x + 3, 27, os_)
        L.rect(2, 24, 35, 29, b); L.rect(2, 24, 35, 25, cl); L.rect(2, 29, 35, 29, ne)   # asiento
        for x in (2, 31):                                             # patas de adelante
            L.rect(x, 30, x + 4, 45, b); L.rect(x, 30, x, 45, cl); L.rect(x + 4, 30, x + 4, 45, os_)
        return terminar(L)
    return f


def _asiento_patio(w, tramos):
    L = obj(w, 60)
    az, cl, os_ = C('#2f69b8'), C('#5a94dc'), C('#1d437c')
    for i, y in enumerate((2, 11, 20)):                               # tablas del respaldo
        bandas(L, 3, y, w - 4, y + 6, '#8a5030', 1.15, 0.8)
        L.rect(3, y, w - 4, y, '#b8764a'); veta(L, 3, y - 1, w - 4, y + 5, '#8a5030', 4)
    xs = [1 + round(i * (w - 7) / tramos) for i in range(tramos + 1)]
    for x in xs:                                                      # parales de hierro
        L.rect(x, 0, x + 4, 59, az); L.rect(x, 0, x, 59, cl); L.rect(x + 4, 1, x + 4, 59, os_)
        L.rect(x - 1, 57, x + 5, 59, os_)
    L.rect(0, 31, w - 1, 37, '#a0643a'); L.rect(0, 31, w - 1, 32, '#c98a58'); L.rect(0, 37, w - 1, 38, '#5a3420')
    L.rect(2, 39, w - 3, 41, os_)
    for x in (0, w - 6):                                              # brazos
        L.rect(x, 22, x + 5, 25, az); L.rect(x, 22, x + 5, 22, cl)
    return terminar(L)


def banca():
    return _asiento_patio(104, 2)


def silla_patio():
    return _asiento_patio(46, 1)


def molinillo():
    """Molinillo de café, de frente."""
    L = obj(52, 72)
    L.rect(25, 4, 28, 22, '#8a929a'); L.rect(25, 4, 25, 22, '#c9d0d6')          # eje y manivela
    L.rect(26, 4, 47, 6, '#8a929a'); L.rect(26, 4, 47, 4, '#c9d0d6')
    L.rect(44, 0, 50, 8, '#8a4a28'); L.rect(45, 0, 46, 7, '#c07a48')
    L.ell(10, 13, 43, 21, '#6a727a'); L.ell(13, 14, 40, 20, '#4a2a1c')           # tolva con el café
    for x, y in ((18, 16), (23, 18), (31, 16), (35, 18), (28, 17)):
        L.px(x, y, '#8a5434')
    for y in range(18, 32):
        m = int((y - 18) ** 1.25 / 3)
        bandas(L, 10 + m, y, 43 - m, y, '#aab2ba', 1.2, 0.68)
    L.rect(25, 4, 28, 16, '#8a929a')
    L.rect(19, 32, 34, 34, '#7a828a')
    bevel(L, 2, 35, 51, 40, MAD_L, 1.2, 0.72)                                   # caja
    bandas(L, 5, 41, 48, 66, MADERA, 1.18, 0.74); veta(L, 5, 40, 48, 66, MADERA, 5)
    bevel(L, 13, 45, 40, 60, MAD_L, 1.18, 0.74); L.circ(26, 52, 2, '#e6c26a'); L.px(25, 51, '#fff2b0')
    bevel(L, 0, 67, 51, 71, MAD_L, 1.15, 0.68)
    return terminar(L)


def cafe_britt():
    """Bolsa de café parada, de frente."""
    L = obj(42, 62)
    pa = '#e2b87c'
    L.poly([(6, 8), (35, 8), (41, 24), (41, 61), (0, 61), (0, 24)], pa)
    L.poly([(35, 8), (41, 24), (41, 61), (36, 61), (36, 24), (32, 8)], '#b98a54')
    L.poly([(6, 8), (9, 8), (3, 24), (3, 61), (0, 61), (0, 24)], '#f2d29c')
    bevel(L, 5, 0, 36, 8, '#c99a60', 1.2, 0.72); L.rect(7, 4, 34, 4, '#8a5c34')  # doblez
    L.rect(6, 14, 35, 34, '#5c2c24'); L.rect(6, 14, 35, 14, '#7d443a')           # etiqueta
    L.rect(12, 18, 29, 19, '#f0dcb0'); L.rect(15, 22, 26, 22, '#d8b47c')
    for i, t in enumerate(('110 110 1 111 111', '101 101 1 010 010', '110 110 1 010 010', '101 101 1 010 010', '110 101 1 010 010')):
        x = 11
        for ch in t:
            if ch == '1':
                L.px(x, 26 + i, '#f0dcb0')
            x += 1
    L.ell(15, 38, 27, 47, '#5c2c24'); L.line([(17, 45), (21, 42), (25, 40)], '#a8683c')   # el grano
    L.rect(0, 51, 41, 61, '#2f7a42'); L.rect(0, 51, 41, 51, '#5aa862'); L.rect(36, 51, 41, 61, '#1f5a34')
    L.poly([(0, 51), (8, 47), (16, 51)], '#2f7a42'); L.poly([(24, 51), (34, 46), (41, 51)], '#2f7a42')
    return terminar(L)


def botas():
    """Un par de botas de hule de lado, las dos en el piso."""
    def una(k):
        B = obj(38, 60)
        b = shade(C('#74713f'), k); cl, os_ = shade(b, 1.28), shade(b, 0.7)
        B.poly([(3, 2), (21, 2), (22, 36), (27, 42), (36, 46), (37, 55), (2, 55), (3, 40)], b)
        B.poly([(3, 2), (7, 2), (6, 40), (5, 54), (2, 54), (3, 40)], cl)
        B.poly([(18, 5), (21, 5), (22, 36), (27, 42), (36, 46), (37, 50), (24, 46), (18, 38)], os_)
        B.rect(2, 0, 22, 4, cl); B.rect(2, 4, 22, 4, os_); B.rect(5, 1, 19, 1, '#2c2a1c')
        for y in (32, 36):
            B.line([(8, y), (16, y + 1)], os_)
        B.rect(1, 55, 37, 59, '#4a4630'); B.rect(1, 55, 37, 55, '#8a8458')
        for x in range(3, 37, 4):
            B.px(x, 59, '#23211a')
        for x, y in ((10, 48), (14, 50), (24, 51), (9, 20), (30, 50)):
            B.rect(x, y, x + 1, y, '#8a5a34')
        return terminar(B)
    P = Image.new('RGBA', (60, 62))
    P.alpha_composite(una(0.72), (20, 0)); P.alpha_composite(una(1.0), (0, 0))
    return P


def paraguero():
    """Paragüero de madera con un paraguas y dos bastones."""
    L = obj(46, 78)
    for x, s in ((8, -1), (36, 1)):                                              # bastones
        L.rect(x, 6, x + 2, 50, '#a8683c'); L.rect(x, 6, x, 50, '#d09058')
        x2 = x + 7 * s
        L.rect(min(x, x2), 2, max(x, x2) + 2, 4, '#a8683c'); L.rect(min(x, x2), 2, max(x, x2) + 2, 2, '#d09058')
        L.rect(x2, 3, x2 + 2, 11, '#a8683c')
    L.rect(22, 4, 23, 20, '#c9d0d6'); L.rect(20, 0, 25, 6, '#6e4024')            # paraguas cerrado
    L.poly([(22, 14), (24, 14), (30, 50), (16, 50)], '#34507c')
    L.poly([(22, 14), (23, 14), (21, 50), (16, 50)], '#5478ac'); L.line([(24, 16), (26, 50)], '#223656')
    bevel(L, 1, 34, 44, 39, MAD_L, 1.2, 0.72)                                    # cajón de tablillas
    L.rect(3, 40, 42, 70, '#2e1c16')
    for x in range(3, 42, 8):
        bandas(L, x, 40, x + 5, 70, MADERA, 1.2, 0.74)
    bevel(L, 1, 68, 44, 73, MAD_L, 1.15, 0.7)
    L.rect(3, 74, 8, 77, MAD_D); L.rect(37, 74, 42, 77, MAD_D)
    return terminar(L)


def saco():
    """Saco de cemento acostado: casi plano arriba, para que se apile bien."""
    L = obj(46, 24)
    L.poly([(4, 1), (41, 1), (45, 7), (45, 18), (42, 23), (3, 23), (0, 18), (0, 7)], '#b8aa8a')
    L.poly([(5, 1), (40, 1), (43, 6), (2, 6)], '#dccfae'); L.rect(4, 20, 41, 23, '#94866a')
    L.rect(12, 8, 33, 17, '#d6342c'); L.rect(14, 10, 31, 11, '#f6f1e4'); L.rect(14, 14, 27, 14, '#f6f1e4')
    for y in range(8, 19, 3):
        L.px(2, y, '#8a7c60'); L.px(43, y, '#8a7c60')
    return terminar(L)


# ---------------------------------------------------------------- de fondo, a su tamaño en la capa
def sofa():
    """El sofá de rayas, de frente."""
    L = obj(158, 84)
    na, ro, te, cr = '#d9772f', '#a8482c', '#4f7f86', '#e8a858'

    def tela(x0, y0, x1, y1, k=1.0):
        for x in range(x0, x1 + 1):
            t = (x - x0) % 16
            c = shade(C(na if t < 6 else cr if t < 8 else te if t < 11 else ro if t < 13 else cr if t < 14 else na), k)
            for y in range(y0, y1 + 1):
                L.px(x, y, shade(c, 0.9) if (y + (x // 2)) % 5 == 0 else c)
        L.rect(x0, y0, x1, y0, shade(C(cr), 1.12 * k)); L.rect(x0, y1, x1, y1, shade(C(ro), 0.6))
        L.rect(x1, y0, x1, y1, shade(C(ro), 0.62))
    for i in range(3):                                      # respaldo de tres cojines, con las esquinas redondeadas
        x = 16 + i * 42
        tela(x, 2, x + 41, 44, 0.94)
        L.rect(x + 3, 1, x + 38, 1, shade(C(cr), 1.1))
        for (px, py) in ((x, 2), (x + 41, 2)):
            L.px(px, py, (0, 0, 0, 0))
    L.rect(16, 43, 141, 46, '#5a2a1c')
    for i in range(3):                                      # cojines del asiento
        x = 16 + i * 42
        tela(x, 46, x + 41, 60, 1.08)
    tela(14, 62, 143, 76, 0.84)
    for x in (0, 140):                                      # brazos
        tela(x, 34, x + 17, 77, 1.0)
        L.ell(x - 0, 26, x + 17, 42, na); L.ell(x + 3, 29, x + 14, 39, cr); L.ell(x + 6, 32, x + 11, 36, ro)
    for x in (4, 146):
        L.rect(x, 78, x + 7, 83, '#4a2a1c')
    return terminar(L)


def mecedora():
    """Mecedora de madera con petatillo, de lado."""
    L = obj(92, 112)
    m, l, d = '#8a4c2a', '#b8713f', '#552c18'

    def palo(pts, w=4):
        L.line(pts, d, w + 1); L.line(pts, m, w); L.line([(x - 1, y - 1) for x, y in pts], l, 1)
    for i in range(-44, 45):                                # balancines
        x = 46 + i; y = 108 - round((i / 44) ** 2 * 9)
        L.rect(x, y - 3, x, y, m); L.px(x, y - 3, l); L.px(x, y, d)
    palo([(26, 62), (22, 102)]); palo([(66, 62), (70, 102)])     # patas
    palo([(24, 86), (68, 86)], 3)
    palo([(26, 64), (10, 4)], 5)                             # respaldo inclinado
    L.poly([(16, 12), (22, 12), (33, 56), (27, 56)], '#d8b47c')
    for k in range(14, 56, 3):
        L.px(17 + round((k - 12) * .25), k, '#a87c48'); L.px(20 + round((k - 12) * .25), k + 1, '#a87c48')
    palo([(23, 10), (35, 58)], 2)
    L.rect(6, 0, 22, 7, m); L.rect(6, 0, 22, 1, l); L.rect(6, 7, 22, 7, d)
    L.rect(22, 58, 74, 65, m); L.rect(22, 56, 74, 59, '#d8b47c'); L.rect(22, 65, 74, 65, d)   # asiento
    for x in range(24, 74, 4):
        L.px(x, 57, '#a87c48'); L.px(x + 2, 58, '#a87c48')
    palo([(66, 58), (66, 38)], 3); L.rect(18, 35, 76, 39, m); L.rect(18, 35, 76, 36, l); L.rect(18, 39, 76, 39, d)   # brazo
    return terminar(L)


def chancletas():
    """Un par de chancletas de lado, en el piso."""
    L = obj(46, 9)
    for x in (0, 24):
        L.rect(x, 5, x + 21, 6, '#c8844a'); L.rect(x, 7, x + 21, 8, '#6e4024')
        L.line([(x + 6, 5), (x + 11, 1), (x + 17, 5)], '#c23a3a', 2)
    return terminar(L)


def frutera():
    """Los bananos, dentro de una frutera de madera (sueltos se paraban en una punta)."""
    b = limpio(Image.open(os.path.join(PZ, 'bananos_racimo.png')).convert('RGBA'))
    P = Image.new('RGBA', (68, 66))
    P.alpha_composite(b, (2, 0))
    a = np.array(P); a[50:] = 0; P = Image.fromarray(a)
    L = obj(64, 24)
    for y in range(3, 20):
        m = int(((y - 3) / 16) ** 2.2 * 17)
        bandas(L, 1 + m, y, 62 - m, y, '#9a5c34', 1.22, 0.72)
    bevel(L, 0, 0, 63, 4, '#b8764a', 1.25, 0.72)
    for y in (9, 13):
        L.rect(6, y, 55, y, '#7c4828')
    bevel(L, 18, 20, 45, 23, '#7c4828', 1.2, 0.7)
    F = terminar(L)
    P.alpha_composite(F, (1, 66 - 26))
    return limpio(P)


def lizano():
    im = limpio(abrir('lizano'))
    a = np.array(im)
    if tuple(a[-2, 12][:3]) == CONTORNO[:3] or a[-2, 12][:3].mean() < 60:      # ya estaba
        return im
    return contornear(limpio(Image.fromarray(a[:-2])), True)


REDIBUJAR = {
    'libros': (libros, 1), 'silla_roja': (silla('#cf2f34'), 1), 'silla_azul': (silla('#2f86e0'), 1), 'silla_morada': (silla('#8a45a8'), 1),
    'banca': (banca, 1), 'silla_patio': (silla_patio, 1), 'molinillo': (molinillo, None), 'cafe_britt': (cafe_britt, 1),
    'botas': (botas, 1), 'paraguero': (paraguero, 1), 'saco': (saco, 1),
    'bananos': (frutera, None),
}
FONDO = {'sofa': sofa, 'mecedora': mecedora, 'chancletas': chancletas, 'cama': cama, 'inodoro': inodoro}


def main():
    meta = json.load(open(os.path.join(ESC, 'piezas.json'), encoding='utf-8'))
    ims = {n: limpio(abrir(n)) for n in meta}
    for n in LIMPIAR:
        if n not in REDIBUJAR:
            ims[n] = sin_sombra(ims[n])
    if not os.path.exists(os.path.join(PZ, 'bananos_racimo.png')):
        sin_sombra(ims['bananos']).save(os.path.join(PZ, 'bananos_racimo.png'))      # el racimo solo, para poder repetir
    ims['lizano'] = lizano()
    ims['clorox'] = clorox()
    ims['rueda'] = agujeros(ims['rueda'])
    a = np.array(ims['rana1']); m = (a[:, :, 3] > 0) & (a[:, :, :3].min(axis=2) > 190); a[m, :3] = (206, 224, 150); ims['rana1'] = Image.fromarray(a)
    ims['salta2'], ims['salta3'] = saltamontes()
    meta['salta3'] = dict(meta['salta2'])
    for n, (f, hund) in REDIBUJAR.items():
        ims[n] = limpio(f())
        if hund is not None:
            meta[n]['top'] = hund
    for n, f in FONDO.items():
        im = limpio(f()); im.save(os.path.join(PZ, n + '.png'))
        if n in meta:
            ims[n] = im
    limpio(agujeros(abrir('maceta_colgante'))).save(os.path.join(PZ, 'maceta_colgante.png'))
    # rearmar la hoja
    x = y = alto = 0; pos = {}
    for n in meta:
        im = ims[n]
        if x + im.width > 512:
            x, y, alto = 0, y + alto + 2, 0
        pos[n] = (x, y); x += im.width + 2; alto = max(alto, im.height)
    hoja = Image.new('RGBA', (512, y + alto + 2))
    for n, M in meta.items():
        im = ims[n]; im.save(os.path.join(PZ, n + '.png')); hoja.alpha_composite(im, pos[n])
        al = np.asarray(im)[:, :, 3] > 0
        cols = np.where(al[-3:].any(axis=0))[0]
        M.update(x=pos[n][0], y=pos[n][1], w=im.width, h=im.height, pie=[int(cols[0]), int(cols[-1])],
                 perfil=[int(np.argmax(al[:, c])) + M['top'] if al[:, c].any() else -1 for c in range(im.width)])
    hoja.save(os.path.join(ESC, 'piezas.png'), optimize=True)
    json.dump(meta, open(os.path.join(ESC, 'piezas.json'), 'w', encoding='utf-8'), indent=1)
    # capas de fondo que llevan alguno de los muebles redibujados (las paredes y los pisos no se tocan)
    import cuartos2, frente
    for cuarto, f, capas in (('sala', cuartos2.sala, ['medio']), ('cuarto', cuartos2.cuarto, ['medio', 'cerca']),
                             ('corredor', frente.corredor, ['medio']), ('cocina', cuartos2.cocina, ['cerca']), ('bano', cuartos2.bano, ['medio']),
                             ('keylin', frente.casa_keylin, ['medio'])):
        for cid, _, L in f():
            if cid in capas:
                L.im.save(os.path.join(ESC, cuarto, cid + '.png'), optimize=True)
    print('hoja', hoja.size, 'piezas', len(meta))


if __name__ == '__main__':
    main()
