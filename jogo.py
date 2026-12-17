import math
import os
import random
import pygame

pygame.init()

LARGURA, ALTURA = 960, 540
janela = pygame.display.set_mode((LARGURA, ALTURA))
tela = pygame.Surface((LARGURA, ALTURA))   # quadro onde tudo é desenhado (permite tremer a câmera)
pygame.display.set_caption("Anime Fight")
relogio = pygame.time.Clock()
FPS = 60
PASTA = os.path.dirname(os.path.abspath(__file__))

fonte_enorme = pygame.font.SysFont(None, 110)
fonte_grande = pygame.font.SysFont(None, 64)
fonte_media = pygame.font.SysFont(None, 36)
fonte_pequena = pygame.font.SysFont(None, 26)

CHAO = 470
GRAVIDADE = 1
LARG_P, ALT_P = 70, 180      # área de colisão do lutador
ALTURA_SPRITE = 190          # altura do desenho na tela
MOSTRAR_HITBOX = False       # True para ver as áreas de golpe

# ---------------------------------------------------------------
# PERSONAGENS
# tipo "espada": imagem única que precisa de recorte (a que você enviou)
# tipo "folha":  folha de sprites com várias poses lado a lado
# tipo "imagem": qualquer PNG com fundo transparente (animação automática)
# "projetil": "lamina" (onda de corte) ou "bola"
# ---------------------------------------------------------------
PERSONAGENS = [
    {"nome": "LUTADOR 1", "tipo": "espada", "arquivo": "lutador1.png",
     "cor": (60, 140, 200), "cor_proj": (120, 230, 255), "vel": 5, "forca": 1.15,
     "projetil": "lamina"},
    {"nome": "LUTADOR 2", "tipo": "folha", "arquivo": "lutador2.png",
     "cor": (200, 70, 70), "cor_proj": (255, 150, 40), "vel": 6, "forca": 1.0,
     "projetil": "bola"},
]

ATAQUES = {
    "soco":  {"dano": 8,  "duracao": 18, "alcance": 80, "altura": 50,  "recarga": 26},
    "chute": {"dano": 14, "duracao": 26, "alcance": 105, "altura": 110, "recarga": 42},
}

# Golpes de espada (personagens com 1 imagem só):
# recuo = quanto inclina para trás ao preparar | avanco = inclinação ao cortar (negativo = para frente)
# lunge = distância do avanço | tam = tamanho do arco de luz | a0 -> a1 = ângulos do corte
GOLPES_ESPADA = {
    "soco":     {"recuo": 14, "avanco": -24, "lunge": 34, "tam": 230, "a0": 70,  "a1": -55},
    "chute":    {"recuo": 26, "avanco": -34, "lunge": 54, "tam": 300, "a0": 145, "a1": -75},
    "especial": {"recuo": 22, "avanco": -30, "lunge": 22, "tam": 320, "a0": 160, "a1": -90},
}


# ---------------------------------------------------------------
# CARREGAMENTO DE IMAGENS
# ---------------------------------------------------------------
def caminho(nome):
    return os.path.join(PASTA, nome)


def bytes_da_imagem(sup, formato):
    if hasattr(pygame.image, "tobytes"):
        return pygame.image.tobytes(sup, formato)
    return pygame.image.tostring(sup, formato)


def imagem_de_bytes(dados, tamanho, formato):
    if hasattr(pygame.image, "frombytes"):
        return pygame.image.frombytes(dados, tamanho, formato)
    return pygame.image.fromstring(dados, tamanho, formato)


def remover_cores(sup, cores):
    """Deixa transparentes os pixels cujas cores estão no conjunto 'cores'."""
    dados = bytearray(bytes_da_imagem(sup.convert_alpha(), "RGBA"))
    for i in range(0, len(dados), 4):
        if (dados[i], dados[i + 1], dados[i + 2]) in cores:
            dados[i + 3] = 0
    return imagem_de_bytes(bytes(dados), sup.get_size(), "RGBA").convert_alpha()


def fatiar_folha(arq):
    """Separa automaticamente as poses de uma folha de sprites."""
    folha = pygame.image.load(arq).convert()
    larg, alt = folha.get_size()
    cor_fundo = folha.get_at((larg - 1, alt - 1))[:3]
    dados = bytes_da_imagem(folha, "RGB")
    y0 = int(alt * 0.22)  # ignora as miniaturas do topo

    def ocupado(x, y):
        i = (y * larg + x) * 3
        return (dados[i], dados[i + 1], dados[i + 2]) != cor_fundo

    colunas = [any(ocupado(x, y) for y in range(y0, alt)) for x in range(larg)]

    faixas = []
    inicio = None
    for x in range(larg + 1):
        cheia = x < larg and colunas[x]
        if cheia and inicio is None:
            inicio = x
        elif not cheia and inicio is not None:
            if x - inicio >= 20:
                faixas.append((inicio, x - 1))
            inicio = None

    quadros = []
    for a, b in faixas:
        linhas = [y for y in range(y0, alt) if any(ocupado(x, y) for x in range(a, b + 1))]
        area = pygame.Rect(a, linhas[0], b - a + 1, linhas[-1] - linhas[0] + 1)
        quadros.append(remover_cores(folha.subsurface(area).copy(), {cor_fundo}))
    return quadros


def anim_procedural(base):
    """Cria animação a partir de UMA imagem (respirar, inclinar, golpear com a espada...)."""
    bw, bh = base.get_size()

    def esticar(f):
        return pygame.transform.scale(base, (bw, int(bh * f)))

    def girar(graus):
        return pygame.transform.rotate(base, graus)

    escuro = base.copy()
    escuro.fill((80, 80, 80, 0), special_flags=pygame.BLEND_RGB_SUB)
    return {
        "parado":   ([base, esticar(1.015), esticar(1.03), esticar(1.015)], 12),
        "andar":    ([girar(3), base, girar(-3), base], 7),
        "soco":     ([girar(-10)], 1),      # os golpes usam a animação especial de corte
        "chute":    ([girar(-16)], 1),
        "especial": ([girar(-6), girar(-10)], 4),
        "defesa":   ([escuro], 1),
        "dano":     ([girar(8)], 1),
        "ko":       ([girar(90)], 1),
        "base": base,
        "cache": {},
    }


def anim_folha(arq):
    quadros = fatiar_folha(arq)
    fator = ALTURA_SPRITE / max(q.get_height() for q in quadros)
    quadros = [pygame.transform.scale(q, (int(q.get_width() * fator), int(q.get_height() * fator)))
               for q in quadros]

    def f(i):
        return quadros[min(i, len(quadros) - 1)]

    # Ordem das poses na folha: 0 e 1 parado | 2 golpe | 3 defesa | 4 especial | 5 derrotado
    return {
        "parado":   ([f(0), f(1)], 25),
        "andar":    ([f(0), f(1)], 9),
        "soco":     ([f(2)], 1),
        "chute":    ([f(2)], 1),
        "especial": ([f(4)], 1),
        "defesa":   ([f(3)], 1),
        "dano":     ([f(1)], 1),
        "ko":       ([f(5)], 1),
    }


def anim_espada(arq):
    img = pygame.image.load(arq).convert()
    recorte = img.subsurface(pygame.Rect(160, 25, 330, 510)).copy()
    recorte = remover_cores(recorte, {(27, 37, 51), (51, 70, 94)})  # tira o xadrez do fundo
    recorte.fill((0, 0, 0, 0), pygame.Rect(300, 450, 30, 60))        # apaga a marca do canto
    base = pygame.transform.scale(recorte, (recorte.get_width() // 2, recorte.get_height() // 2))
    return anim_procedural(base)


def anim_imagem(arq):
    img = pygame.image.load(arq).convert_alpha()
    fator = ALTURA_SPRITE / img.get_height()
    base = pygame.transform.scale(img, (int(img.get_width() * fator), ALTURA_SPRITE))
    return anim_procedural(base)


def anim_retangulo(cor):
    """Plano B: se a imagem não existir, usa um retângulo colorido."""
    corpo = pygame.Surface((LARG_P, ALT_P), pygame.SRCALPHA)
    corpo.fill(cor)
    claro = pygame.Surface((LARG_P, ALT_P), pygame.SRCALPHA)
    claro.fill(tuple(min(255, c + 70) for c in cor))
    caido = pygame.Surface((ALT_P, LARG_P), pygame.SRCALPHA)
    caido.fill(cor)
    return {"parado": ([corpo], 1), "andar": ([corpo, claro], 8), "soco": ([claro], 1),
            "chute": ([claro], 1), "especial": ([claro], 1), "defesa": ([corpo], 1),
            "dano": ([corpo], 1), "ko": ([caido], 1)}


def carregar_animacoes(p):
    arq = caminho(p["arquivo"])
    if os.path.exists(arq):
        try:
            if p["tipo"] == "folha":
                return anim_folha(arq)
            if p["tipo"] == "espada":
                return anim_espada(arq)
            return anim_imagem(arq)
        except Exception as erro:
            print("Erro ao carregar", p["arquivo"], "->", erro)
    else:
        print("Arquivo não encontrado:", arq, "(usando retângulo)")
    return anim_retangulo(p["cor"])


def carregar_cenario():
    arq = caminho("cenario.png")
    if os.path.exists(arq):
        img = pygame.image.load(arq).convert()
        altura = int(LARGURA * img.get_height() / img.get_width())
        return pygame.transform.smoothscale(img, (LARGURA, altura)), ALTURA - altura
    print("Arquivo não encontrado:", arq, "(usando fundo simples)")
    fundo = pygame.Surface((LARGURA, ALTURA))
    fundo.fill((25, 20, 45))
    pygame.draw.rect(fundo, (70, 55, 55), (0, CHAO, LARGURA, ALTURA - CHAO))
    return fundo, 0


ANIMS = [carregar_animacoes(p) for p in PERSONAGENS]
CENARIO, CENARIO_Y = carregar_cenario()


def desenhar_cenario():
    tela.blit(CENARIO, (0, CENARIO_Y))


def texto(msg, fonte, cor, centro):
    sombra = fonte.render(msg, True, (0, 0, 0))
    tela.blit(sombra, sombra.get_rect(center=(centro[0] + 2, centro[1] + 2)))
    img = fonte.render(msg, True, cor)
    tela.blit(img, img.get_rect(center=centro))


# ---------------------------------------------------------------
# EFEITOS (faíscas, tremor de câmera, pausa no impacto)
# ---------------------------------------------------------------
faiscas = []
efeitos = {"parada": 0, "tremor": 0}


def impacto(x, y, cor, forte=True):
    n = 22 if forte else 6
    for _ in range(n):
        ang = random.uniform(0, 6.283)
        vel = random.uniform(2, 9)
        faiscas.append({"x": x, "y": y, "vx": math.cos(ang) * vel, "vy": math.sin(ang) * vel,
                        "vida": random.randint(10, 20), "cor": cor})
    efeitos["parada"] = 5 if forte else 0
    efeitos["tremor"] = 10 if forte else 2


def atualizar_faiscas():
    for f in faiscas:
        f["x"] += f["vx"]
        f["y"] += f["vy"]
        f["vy"] += 0.35
        f["vida"] -= 1
    faiscas[:] = [f for f in faiscas if f["vida"] > 0]


def desenhar_faiscas():
    for f in faiscas:
        ini = (f["x"], f["y"])
        fim = (f["x"] - f["vx"] * 2, f["y"] - f["vy"] * 2)
        pygame.draw.line(tela, f["cor"], ini, fim, 4)
        pygame.draw.line(tela, (255, 255, 255), ini, fim, 1)


def pose_golpe(g, p):
    """Devolve (ângulo, avanço) do corpo em cada instante p (0 a 1) do golpe de espada."""
    if p < 0.25:                      # prepara: inclina para trás e recua um pouco
        t = p / 0.25
        return g["recuo"] * t, -8 * t
    if p < 0.55:                      # corta: inclina para frente e avança rápido
        t = (p - 0.25) / 0.30
        t = 1 - (1 - t) ** 2
        return g["recuo"] + (g["avanco"] - g["recuo"]) * t, -8 + (g["lunge"] + 8) * t
    t = (p - 0.55) / 0.45             # recupera: volta para a posição inicial
    return g["avanco"] * (1 - t), g["lunge"] * (1 - t)


def girar_no_pe(anims, base, graus, direcao, pe):
    """Gira a imagem em volta dos pés (e não do centro), como um corpo de verdade."""
    graus = int(round(graus))
    cache = anims["cache"]
    if graus not in cache:
        cache[graus] = pygame.transform.rotate(base, graus)
    img = cache[graus]
    h = base.get_height()
    rad = math.radians(graus)
    dx = -(h / 2) * math.sin(rad)
    dy = -(h / 2) * math.cos(rad)
    if direcao == -1:
        img = pygame.transform.flip(img, True, False)
        dx = -dx
    return img, img.get_rect(center=(int(pe[0] + dx), int(pe[1] + dy)))


def desenhar_corte(lutador, g, p):
    """Arco de luz do golpe de espada (efeito desenhado por código)."""
    ini, fim = 0.25, 0.60
    if p < ini or p > fim + 0.25:
        return
    t = min(1.0, (p - ini) / (fim - ini))
    sumir = 1.0 - max(0.0, (p - fim) / 0.25)
    tam = g["tam"]
    sup = pygame.Surface((tam, tam), pygame.SRCALPHA)
    centro = tam / 2
    raio = tam * 0.45
    cabeca = g["a0"] + (g["a1"] - g["a0"]) * t
    cauda = min(g["a0"], cabeca + 85)
    if cauda - cabeca < 2:
        return
    for escala, cor in ((1.0, (80, 220, 255)), (0.5, (255, 255, 255))):
        externo, interno = [], []
        passos = 12
        for i in range(passos + 1):
            a = cabeca + (cauda - cabeca) * i / passos
            afina = 1 - i / passos                 # grosso na ponta, fino na cauda
            esp = 28 * afina * escala
            rad = math.radians(a)
            externo.append((centro + raio * math.cos(rad), centro - raio * math.sin(rad)))
            interno.append((centro + (raio - esp) * math.cos(rad), centro - (raio - esp) * math.sin(rad)))
        pygame.draw.polygon(sup, (*cor, int(235 * sumir)), externo + interno[::-1])
    if lutador.direcao == -1:
        sup = pygame.transform.flip(sup, True, False)
    pos = (lutador.rect.centerx + lutador.direcao * 40, lutador.rect.centery - 20)
    tela.blit(sup, sup.get_rect(center=pos))


def desenhar_lamina(rect, cor, direcao):
    """Onda de corte em forma de meia-lua (projétil do golpe especial)."""
    w, h = rect.size
    sup = pygame.Surface((w, h), pygame.SRCALPHA)
    raio = h * 0.45
    cx, cy = w - raio - 1, h / 2
    for escala, c in ((1.0, cor), (0.5, (255, 255, 255))):
        externo, interno = [], []
        for i in range(13):
            a = -70 + 140 * i / 12
            afina = 1 - abs(a) / 70
            esp = w * 0.55 * afina * escala
            rad = math.radians(a)
            externo.append((cx + raio * math.cos(rad), cy - raio * math.sin(rad)))
            interno.append((cx + (raio - esp) * math.cos(rad), cy - (raio - esp) * math.sin(rad)))
        pygame.draw.polygon(sup, (*c, 240), externo + interno[::-1])
    if direcao == -1:
        sup = pygame.transform.flip(sup, True, False)
    tela.blit(sup, rect)


# ---------------------------------------------------------------
# CLASSES
# ---------------------------------------------------------------
class Projetil:
    def __init__(self, dono):
        self.dono = dono
        self.forma = dono.dados.get("projetil", "bola")
        if self.forma == "lamina":
            larg, alt = 56, 90
            y = dono.rect.centery - alt // 2
            self.vel = 13 * dono.direcao
        else:
            larg, alt = 40, 28
            y = dono.rect.y + 60
            self.vel = 11 * dono.direcao
        x = dono.rect.right if dono.direcao == 1 else dono.rect.left - larg
        self.rect = pygame.Rect(x, y, larg, alt)
        self.vivo = True

    def atualizar(self, alvo):
        self.rect.x += self.vel
        if not tela.get_rect().colliderect(self.rect):
            self.vivo = False
        elif self.rect.colliderect(alvo.rect) and alvo.vida > 0:
            alvo.receber_golpe(15 * self.dono.dados["forca"], self.dono.direcao,
                               self.dono.dados["cor_proj"])
            self.dono.energia = min(100, self.dono.energia + 10)
            self.vivo = False

    def desenhar(self):
        cor = self.dono.dados["cor_proj"]
        if self.forma == "lamina":
            desenhar_lamina(self.rect, cor, self.dono.direcao)
        else:
            pygame.draw.ellipse(tela, cor, self.rect)
            pygame.draw.ellipse(tela, (255, 255, 255), self.rect.inflate(-18, -10))


class Lutador:
    def __init__(self, dados, anims, x, direcao):
        self.dados = dados
        self.anims = anims
        self.rect = pygame.Rect(x, CHAO - ALT_P, LARG_P, ALT_P)
        self.direcao = direcao
        self.vel_y = 0
        self.no_chao = True
        self.vida = 100
        self.energia = 0
        self.ataque = None
        self.tipo_ataque = ""
        self.tempo_ataque = 0
        self.dur_ataque = 1
        self.pendente = False       # especial esperando o momento certo de sair
        self.recarga = 0
        self.acertou = False
        self.bloqueando = False
        self.atordoado = 0
        self.andando = False
        self.tick = 0
        self.rastro = []            # imagens "fantasma" do golpe

    def livre(self):
        return self.atordoado == 0 and self.tempo_ataque == 0 and self.vida > 0

    def mover(self, dx):
        if self.livre() and not self.bloqueando:
            self.rect.x += dx * self.dados["vel"]
            self.andando = True

    def pular(self):
        if self.no_chao and self.livre() and not self.bloqueando:
            self.vel_y = -20
            self.no_chao = False

    def atacar(self, tipo):
        if self.recarga == 0 and self.livre() and not self.bloqueando:
            self.ataque = ATAQUES[tipo]
            self.tipo_ataque = tipo
            self.dur_ataque = self.ataque["duracao"]
            self.tempo_ataque = self.dur_ataque
            self.recarga = self.ataque["recarga"]
            self.acertou = False

    def especial(self):
        if self.energia >= 50 and self.recarga == 0 and self.livre() and not self.bloqueando:
            self.energia -= 50
            self.recarga = 50
            self.ataque = None
            self.tipo_ataque = "especial"
            self.dur_ataque = 28
            self.tempo_ataque = 28
            self.pendente = True

    def progresso(self):
        return 1 - self.tempo_ataque / self.dur_ataque

    def hitbox(self):
        if self.tempo_ataque <= 0 or not self.ataque:
            return None
        if not 0.25 <= self.progresso() <= 0.62:     # só machuca na hora do corte
            return None
        a = self.ataque
        y = self.rect.y + a["altura"]
        if self.direcao == 1:
            return pygame.Rect(self.rect.right, y, a["alcance"], 30)
        return pygame.Rect(self.rect.left - a["alcance"], y, a["alcance"], 30)

    def receber_golpe(self, dano, dir_golpe, cor=(255, 255, 255)):
        defendeu = self.bloqueando and self.direcao == -dir_golpe
        ponto = (self.rect.centerx - dir_golpe * 10, self.rect.centery - 30)
        if defendeu:
            dano *= 0.2
            self.rect.x += dir_golpe * 6
            self.atordoado = 4
            impacto(ponto[0], ponto[1], (255, 255, 255), forte=False)
        else:
            self.rect.x += dir_golpe * 18
            self.atordoado = 16
            self.tempo_ataque = 0
            impacto(ponto[0], ponto[1], cor, forte=True)
        self.vida = max(0, self.vida - dano)

    def estado(self):
        if self.vida <= 0:
            return "ko"
        if self.atordoado > 0:
            return "dano"
        if self.bloqueando:
            return "defesa"
        if self.tempo_ataque > 0:
            return self.tipo_ataque
        if self.andando:
            return "andar"
        return "parado"

    def atualizar(self, projeteis):
        if self.tempo_ataque == 0:
            self.pendente = False
        if self.pendente and self.progresso() >= 0.4:   # solta o projétil no meio do golpe
            projeteis.append(Projetil(self))
            self.pendente = False

        self.vel_y += GRAVIDADE
        self.rect.y += self.vel_y
        if self.rect.bottom >= CHAO:
            self.rect.bottom = CHAO
            self.vel_y = 0
            self.no_chao = True
        self.rect.clamp_ip(tela.get_rect())

        if self.tempo_ataque > 0:
            self.tempo_ataque -= 1
        if self.recarga > 0:
            self.recarga -= 1
        if self.atordoado > 0:
            self.atordoado -= 1
        if self.vida > 0:
            self.energia = min(100, self.energia + 0.12)

    def desenhar(self):
        est = self.estado()
        base = self.anims.get("base")
        atacando = est in ("soco", "chute", "especial")
        self.tick += 1
        p = self.progresso() if atacando else 0
        pe = (self.rect.centerx, self.rect.bottom)
        golpe_espada = atacando and base is not None

        if golpe_espada:
            g = GOLPES_ESPADA[est]
            ang, avanco = pose_golpe(g, p)
            img, pos = girar_no_pe(self.anims, base, ang, self.direcao,
                                   (pe[0] + avanco * self.direcao, pe[1]))
        else:
            quadros, ritmo = self.anims[est]
            img = quadros[(self.tick // ritmo) % len(quadros)]
            if self.direcao == -1:
                img = pygame.transform.flip(img, True, False)
            desloc_x = 0
            if atacando:
                desloc_x = self.direcao * (14 if est == "chute" else 8)
            if est == "dano":
                desloc_x = random.randint(-3, 3)
                if (self.atordoado // 2) % 2 == 0:       # pisca em branco ao apanhar
                    img = img.copy()
                    img.fill((150, 150, 150, 0), special_flags=pygame.BLEND_RGB_ADD)
            pos = img.get_rect(midbottom=(pe[0] + desloc_x, pe[1]))

        # sombra no chão
        sombra = pygame.Surface((100, 18), pygame.SRCALPHA)
        pygame.draw.ellipse(sombra, (0, 0, 0, 90), sombra.get_rect())
        tela.blit(sombra, sombra.get_rect(center=(self.rect.centerx, CHAO + 4)))

        # rastro (imagens fantasmas que somem)
        if atacando and 0.2 <= p <= 0.75:
            fantasma = img.copy()
            fantasma.fill((0, 110, 150, 0), special_flags=pygame.BLEND_RGB_ADD)
            self.rastro.append([fantasma, pos.topleft, 7])
        for r in self.rastro:
            r[0].set_alpha(int(120 * r[2] / 7))
            tela.blit(r[0], r[1])
            r[2] -= 1
        self.rastro = [r for r in self.rastro if r[2] > 0]

        # aura do golpe especial
        if est == "especial":
            aura = pygame.Surface((220, 220), pygame.SRCALPHA)
            raio = 60 + (self.tick % 10) * 4
            pygame.draw.circle(aura, (*self.dados["cor_proj"], 90), (110, 110), raio)
            tela.blit(aura, aura.get_rect(center=self.rect.center))

        tela.blit(img, pos)

        if golpe_espada:
            desenhar_corte(self, GOLPES_ESPADA[est], p)
        if self.bloqueando:
            pygame.draw.rect(tela, (255, 255, 255), self.rect.inflate(10, 10), 3)
        if MOSTRAR_HITBOX:
            golpe = self.hitbox()
            if golpe:
                pygame.draw.rect(tela, (255, 255, 0), golpe, 2)


# ---------------------------------------------------------------
# FUNÇÕES DO JOGO
# ---------------------------------------------------------------
def verificar_golpe(atacante, alvo):
    golpe = atacante.hitbox()
    if golpe and not atacante.acertou and alvo.vida > 0 and golpe.colliderect(alvo.rect):
        atacante.acertou = True
        dano = atacante.ataque["dano"] * atacante.dados["forca"]
        alvo.receber_golpe(dano, atacante.direcao, atacante.dados["cor_proj"])
        atacante.energia = min(100, atacante.energia + 8)


def separar(a, b):
    if a.rect.colliderect(b.rect) and a.no_chao and b.no_chao:
        if a.rect.centerx < b.rect.centerx:
            a.rect.x -= 3
            b.rect.x += 3
        else:
            a.rect.x += 3
            b.rect.x -= 3


def ia(cpu, alvo, projeteis):
    cpu.bloqueando = False
    if not cpu.livre():
        return
    dist = alvo.rect.centerx - cpu.rect.centerx
    alvo_atacando = alvo.tempo_ataque > 0 or any(p.dono is alvo for p in projeteis)
    if abs(dist) < 160 and alvo_atacando and cpu.no_chao and random.random() < 0.25:
        cpu.bloqueando = True
        return
    if abs(dist) > 130:
        cpu.mover(1 if dist > 0 else -1)
    else:
        r = random.random()
        if r < 0.03:
            cpu.atacar("soco")
        elif r < 0.05:
            cpu.atacar("chute")
    if abs(dist) > 300 and random.random() < 0.02:
        cpu.especial()
    if random.random() < 0.004:
        cpu.pular()


def barra(x, y, w, h, valor, cor, invertida=False):
    pygame.draw.rect(tela, (60, 0, 0), (x, y, w, h))
    largura = int(w * valor / 100)
    if invertida:
        pygame.draw.rect(tela, cor, (x + w - largura, y, largura, h))
    else:
        pygame.draw.rect(tela, cor, (x, y, largura, h))
    pygame.draw.rect(tela, (255, 255, 255), (x, y, w, h), 2)


def hud():
    barra(20, 20, 380, 26, jogador.vida, (230, 200, 0))
    barra(LARGURA - 400, 20, 380, 26, inimigo.vida, (230, 200, 0), invertida=True)
    barra(20, 52, 380, 10, jogador.energia, (60, 160, 255))
    barra(LARGURA - 400, 52, 380, 10, inimigo.energia, (60, 160, 255), invertida=True)
    texto(jogador.dados["nome"], fonte_pequena, (255, 255, 255), (20 + 60, 76))
    texto(inimigo.dados["nome"], fonte_pequena, (255, 255, 255), (LARGURA - 20 - 60, 76))
    for i in range(2):
        cor_j = (255, 215, 0) if i < vit_j else (70, 70, 70)
        cor_i = (255, 215, 0) if i < vit_i else (70, 70, 70)
        pygame.draw.circle(tela, cor_j, (420 - i * 24, 90), 8)
        pygame.draw.circle(tela, cor_i, (LARGURA - 420 + i * 24, 90), 8)
    segundos = max(0, (tempo + FPS - 1) // FPS)
    texto(str(segundos), fonte_grande, (255, 255, 255), (LARGURA // 2, 40))


# ---------------------------------------------------------------
# ESTADO DO JOGO
# ---------------------------------------------------------------
estado = "menu"      # menu, luta, fim
sel = 0
jogador = inimigo = None
projeteis = []
vit_j = vit_i = 0
num_round = 1
fase = "intro"       # intro, luta, ko
fase_timer = 0
tempo = 60 * FPS
msg = ""
idx_j = idx_i = 0


def iniciar_partida():
    global idx_j, idx_i, vit_j, vit_i, num_round, estado
    idx_j = sel
    idx_i = random.choice([i for i in range(len(PERSONAGENS)) if i != idx_j] or [idx_j])
    vit_j = vit_i = 0
    num_round = 1
    estado = "luta"
    iniciar_round()


def iniciar_round():
    global jogador, inimigo, projeteis, fase, fase_timer, tempo
    jogador = Lutador(PERSONAGENS[idx_j], ANIMS[idx_j], 200, 1)
    inimigo = Lutador(PERSONAGENS[idx_i], ANIMS[idx_i], 690, -1)
    projeteis = []
    faiscas.clear()
    fase = "intro"
    fase_timer = 120
    tempo = 60 * FPS


def terminar_round():
    global vit_j, vit_i, fase, fase_timer, msg
    msg = "K.O.!" if (jogador.vida <= 0 or inimigo.vida <= 0) else "TEMPO!"
    if jogador.vida > inimigo.vida:
        vit_j += 1
    elif inimigo.vida > jogador.vida:
        vit_i += 1
    else:
        msg = "EMPATE!"
    fase = "ko"
    fase_timer = 170


# ---------------------------------------------------------------
# LOOP PRINCIPAL
# ---------------------------------------------------------------
rodando = True
while rodando:
    for evento in pygame.event.get():
        if evento.type == pygame.QUIT:
            rodando = False
        if evento.type == pygame.KEYDOWN:
            if estado == "menu":
                if evento.key in (pygame.K_LEFT, pygame.K_a):
                    sel = (sel - 1) % len(PERSONAGENS)
                if evento.key in (pygame.K_RIGHT, pygame.K_d):
                    sel = (sel + 1) % len(PERSONAGENS)
                if evento.key in (pygame.K_RETURN, pygame.K_SPACE):
                    iniciar_partida()
            elif estado == "luta":
                if evento.key == pygame.K_ESCAPE:
                    estado = "menu"
                elif fase == "luta":
                    if evento.key == pygame.K_j:
                        jogador.atacar("soco")
                    if evento.key == pygame.K_k:
                        jogador.atacar("chute")
                    if evento.key == pygame.K_i:
                        jogador.especial()
            elif estado == "fim":
                if evento.key == pygame.K_RETURN:
                    estado = "menu"

    # ---------------- MENU ----------------
    if estado == "menu":
        desenhar_cenario()
        texto("ANIME FIGHT", fonte_enorme, (255, 220, 80), (LARGURA // 2, 90))
        texto("Escolha seu lutador (setas) e aperte ENTER", fonte_media, (255, 255, 255), (LARGURA // 2, 150))
        n = len(PERSONAGENS)
        for i, p in enumerate(PERSONAGENS):
            caixa = pygame.Rect(0, 170, 240, 320)
            caixa.centerx = int(LARGURA // 2 + (i - (n - 1) / 2) * 270)
            painel = pygame.Surface(caixa.size, pygame.SRCALPHA)
            painel.fill((0, 0, 0, 140))
            tela.blit(painel, caixa)
            borda = (255, 255, 0) if i == sel else (120, 120, 120)
            pygame.draw.rect(tela, borda, caixa, 5 if i == sel else 2)
            miniatura = ANIMS[i]["parado"][0][0]
            tela.blit(miniatura, miniatura.get_rect(midbottom=(caixa.centerx, caixa.bottom - 15)))
            texto(p["nome"], fonte_media, (255, 255, 255), (caixa.centerx, caixa.top + 22))
        texto("A/D mover | W pular | J soco | K chute | L bloquear | I especial",
              fonte_pequena, (255, 255, 255), (LARGURA // 2, 518))

    # ---------------- LUTA ----------------
    elif estado == "luta":
        if fase == "intro":
            fase_timer -= 1
            if fase_timer <= 0:
                fase = "luta"
        elif fase == "luta":
            if efeitos["parada"] > 0:            # pausa rápida no impacto (dá peso ao golpe)
                efeitos["parada"] -= 1
            else:
                jogador.andando = False
                inimigo.andando = False

                teclas = pygame.key.get_pressed()
                jogador.bloqueando = bool(teclas[pygame.K_l]) and jogador.no_chao and jogador.livre()
                if teclas[pygame.K_a] or teclas[pygame.K_LEFT]:
                    jogador.mover(-1)
                if teclas[pygame.K_d] or teclas[pygame.K_RIGHT]:
                    jogador.mover(1)
                if teclas[pygame.K_w] or teclas[pygame.K_UP] or teclas[pygame.K_SPACE]:
                    jogador.pular()

                ia(inimigo, jogador, projeteis)

                for a, b in ((jogador, inimigo), (inimigo, jogador)):
                    if a.tempo_ataque == 0:
                        a.direcao = 1 if b.rect.centerx > a.rect.centerx else -1

                jogador.atualizar(projeteis)
                inimigo.atualizar(projeteis)
                separar(jogador, inimigo)
                verificar_golpe(jogador, inimigo)
                verificar_golpe(inimigo, jogador)
                for p in projeteis:
                    p.atualizar(inimigo if p.dono is jogador else jogador)
                projeteis = [p for p in projeteis if p.vivo]
                atualizar_faiscas()

                tempo -= 1
                if jogador.vida <= 0 or inimigo.vida <= 0 or tempo <= 0:
                    terminar_round()
        elif fase == "ko":
            jogador.atualizar(projeteis)
            inimigo.atualizar(projeteis)
            atualizar_faiscas()
            fase_timer -= 1
            if fase_timer <= 0:
                if vit_j >= 2 or vit_i >= 2:
                    estado = "fim"
                else:
                    num_round += 1
                    iniciar_round()

        if estado == "luta":
            desenhar_cenario()
            jogador.desenhar()
            inimigo.desenhar()
            for p in projeteis:
                p.desenhar()
            desenhar_faiscas()
            hud()
            if fase == "intro":
                if fase_timer > 50:
                    texto(f"ROUND {num_round}", fonte_enorme, (255, 255, 255), (LARGURA // 2, 230))
                else:
                    texto("FIGHT!", fonte_enorme, (255, 60, 60), (LARGURA // 2, 230))
            elif fase == "ko":
                texto(msg, fonte_enorme, (255, 60, 60), (LARGURA // 2, 220))

    # ---------------- FIM ----------------
    if estado == "fim":
        desenhar_cenario()
        if vit_j >= 2:
            texto("VOCÊ VENCEU!", fonte_enorme, (255, 215, 0), (LARGURA // 2, 200))
        else:
            texto("VOCÊ PERDEU!", fonte_enorme, (255, 60, 60), (LARGURA // 2, 200))
        texto(f"{PERSONAGENS[idx_j]['nome']} {vit_j} x {vit_i} {PERSONAGENS[idx_i]['nome']}",
              fonte_grande, (255, 255, 255), (LARGURA // 2, 300))
        texto("Aperte ENTER para voltar ao menu", fonte_media, (255, 255, 255), (LARGURA // 2, 380))

    # Mostra o quadro na janela (com tremor de câmera quando há impacto)
    desvio = (0, 0)
    if efeitos["tremor"] > 0:
        efeitos["tremor"] -= 1
        desvio = (random.randint(-5, 5), random.randint(-3, 3))
    janela.fill((0, 0, 0))
    janela.blit(tela, desvio)
    pygame.display.flip()
    relogio.tick(FPS)

pygame.quit()