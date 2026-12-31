import pygame
import random
import os
import sys
import json
import socket
import threading
import queue
import time
import hashlib

# EXE化（PyInstaller）対応: characters/ stages/ fonts/ を相対パスで読むため、
# 起動場所によらず素材のあるフォルダへ移動する。
# onefile EXEでは展開先(sys._MEIPASS)、通常実行ではこのファイルのあるフォルダ。
try:
    _BASE_DIR = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.abspath(__file__))
    os.chdir(_BASE_DIR)
except Exception:
    pass

GAME_VERSION = "1.7.7"  # kbtit超必殺のカレーライス除去＋槍大回転の回転アニメーション

pygame.init()
# 画面スケーリング: ゲーム内部は800x450の論理キャンバス(screen)に描き、
# ウィンドウ(window)へ縦横比を保って拡大表示する。ウィンドウを小さく/大きくしても
# レイアウトが崩れず、余白はレターボックス（黒帯）になる。F11でフルスクリーン。
LOGICAL_W, LOGICAL_H = 800, 450
window_size = (960, 540)
window = pygame.display.set_mode(window_size, pygame.RESIZABLE)
pygame.display.set_caption("StraightFighter ※They are gay  Ver. " + GAME_VERSION)
screen = pygame.Surface((LOGICAL_W, LOGICAL_H))
clock = pygame.time.Clock()
_present_cache = {}
def _letterbox_rect():
    ww, wh = window.get_size()
    scale = min(ww / LOGICAL_W, wh / LOGICAL_H)
    w = max(1, int(LOGICAL_W * scale)); h = max(1, int(LOGICAL_H * scale))
    return pygame.Rect((ww - w) // 2, (wh - h) // 2, w, h)
def present_frame():
    rect = _letterbox_rect()
    window.fill((5, 6, 14))
    if rect.size == (LOGICAL_W, LOGICAL_H):
        window.blit(screen, rect.topleft)
    else:
        # 同じサイズへの拡大はキャッシュしたサーフェスへ描き直して毎フレームの確保を避ける
        scaled = _present_cache.get(rect.size)
        if scaled is None:
            _present_cache.clear()
            scaled = pygame.Surface(rect.size)
            _present_cache[rect.size] = scaled
        pygame.transform.smoothscale(screen, rect.size, scaled)
        window.blit(scaled, rect.topleft)
    pygame.display.flip()
def to_logical_pos(pos):
    # ウィンドウ座標→論理座標（マウス判定は全部800x450基準のまま使える）
    rect = _letterbox_rect()
    x = (pos[0] - rect.x) * LOGICAL_W / max(1, rect.w)
    y = (pos[1] - rect.y) * LOGICAL_H / max(1, rect.h)
    return (max(0, min(LOGICAL_W - 1, int(x))), max(0, min(LOGICAL_H - 1, int(y))))
def mouse_logical_pos():
    return to_logical_pos(pygame.mouse.get_pos())
JP_FONTS = "yugothicui,yugothic,meiryoui,meiryo,msgothic,msmincho,notosanscjkjp,notosansjp,hiraginokakugothicpron,hiraginosans,ipagothic,takaoexgothic"
def jp_font(size, bold=True):
    # 日本語表示できる太字フォントを優先し、無ければ標準フォントへフォールバック
    f = pygame.font.SysFont(JP_FONTS, size, bold=bold)
    return f if f is not None else pygame.font.SysFont(None, size, bold=bold)
font = jp_font(40)
small_font = jp_font(23)
title_font = jp_font(64)
logo_font = jp_font(76)
stage_font = jp_font(36)
# 近未来フォント（Google Fonts / OFLライセンス）。fonts/ が無ければ日本語フォントで代用
def fut_font(name, size):
    path = os.path.join("fonts", name)
    try:
        return pygame.font.Font(path, size) if os.path.exists(path) else jp_font(size)
    except Exception:
        return jp_font(size)
mode_title_font = fut_font("Orbitron.ttf", 52)      # MODE SELECT: Ethnocentric風
mode_font = fut_font("Audiowide.ttf", 23)  # 項目間隔を広げるため少し小さく（縁取りで視認性は確保）           # 難易度名: Nasalization風
char_title_font = fut_font("Michroma.ttf", 40)      # CHARACTER SELECT: Neogrey風
char_name_font = fut_font("Orbitron.ttf", 18)       # キャラ名
stage_title_font = fut_font("Audiowide.ttf", 46)    # STAGE SELECT: Neuropol風
pause_title_font = fut_font("Orbitron.ttf", 56)     # PAUSE
pause_font = fut_font("Michroma.ttf", 24)           # ポーズ項目
guide_font = fut_font("ShareTechMono.ttf", 21)      # 操作案内: デジタル風
hud_label_font = fut_font("Orbitron.ttf", 27)       # P1 / P2
hud_timer_font = fut_font("Orbitron.ttf", 40)       # 中央タイマー
hud_round_font = fut_font("Orbitron.ttf", 16)       # ROUND表示
hud_name_font = fut_font("Orbitron.ttf", 15)        # キャラ名・難易度
hud_special_font = fut_font("Orbitron.ttf", 16)     # SPECIALゲージ
hud_guide_font = fut_font("ShareTechMono.ttf", 15)  # 下部操作案内
move_title_font = jp_font(34)
move_name_font = jp_font(25)
move_body_font = jp_font(19)
move_small_font = jp_font(17)
announce_font = fut_font("Audiowide.ttf", 82)       # ROUND / FIGHT! / WIN!（近未来・太字）
cutin_font = jp_font(74)                            # 超必殺カットイン
cutin_sub_font = jp_font(24)                        # 超必殺カットイン副題
def glow_text(text, fnt, color, glow=(0,180,255)):
    base = fnt.render(text, True, color)
    halo = fnt.render(text, True, glow)
    edge = fnt.render(text, True, (4, 6, 18))
    surf = pygame.Surface((base.get_width()+12, base.get_height()+12), pygame.SRCALPHA)
    # 明るい背景でも読めるよう、発光の下に暗い縁取りを敷く
    for dx,dy in ((-4,0),(4,0),(0,-4),(0,4),(-3,-3),(3,3),(-3,3),(3,-3)):
        surf.blit(edge, (6+dx, 6+dy))
    for dx,dy in ((-3,0),(3,0),(0,-3),(0,3),(-2,-2),(2,2)):
        surf.blit(halo, (6+dx, 6+dy))
    surf.set_alpha(255)
    surf.blit(base, (6,6))
    return surf
def draw_selection_bar(text_surf, text_pos, width, height, center_x=400):
    # 選択バー（黄色いゲージ状の枠）を、文字の実際の描画範囲の中心に合わせる。
    # glow_text は上下に余白＋フォント内部の余白があるため、固定オフセットだとずれる。
    bbox = text_surf.get_bounding_rect(min_alpha=8)
    cy = text_pos[1] + bbox.centery
    rect = (center_x - width // 2, cy - height // 2, width, height)
    # 選択中の黄色文字が読めるよう、地は暗くして枠だけ黄色にする
    pygame.draw.rect(screen, (24, 26, 10), rect)
    pygame.draw.rect(screen, (255, 220, 0), rect, 3)
    return rect
def draw_mouse_back_button(label="← 戻る"):
    # マウス用の戻るボタン。ホバーで明るくなる
    hover = MOUSE_BACK_RECT.collidepoint(mouse_logical_pos())
    pygame.draw.rect(screen, (35, 70, 130) if hover else (16, 28, 58), MOUSE_BACK_RECT)
    pygame.draw.rect(screen, (140, 220, 255) if hover else (90, 140, 220), MOUSE_BACK_RECT, 2)
    t = move_small_font.render(label, True, (255, 255, 255))
    screen.blit(t, (MOUSE_BACK_RECT.centerx - t.get_width() // 2,
                    MOUSE_BACK_RECT.centery - t.get_height() // 2))
def blit_centered_fit(surf, y, max_width=780):
    # 横に長すぎる案内文は画面からはみ出さないよう縮小して中央に置く
    if surf.get_width() > max_width:
        scale = max_width / surf.get_width()
        surf = pygame.transform.smoothscale(surf, (max_width, max(1, int(surf.get_height() * scale))))
    # 明るいステージ上でも読めるよう、案内文の後ろに半透明の暗い帯を敷く
    x = (800 - surf.get_width()) // 2
    band = pygame.Surface((surf.get_width() + 16, surf.get_height() + 6), pygame.SRCALPHA)
    band.fill((4, 8, 22, 150))
    screen.blit(band, (x - 8, y - 3))
    screen.blit(surf, (x, y))
show_hitboxes = False  # F3 / ポーズメニューで切替（見た目だけ。対戦・オンライン同期には影響しない）
def _body_rect(x, y, crouching_now):
    return pygame.Rect(x, y + (50 if crouching_now else 0), 50, 30 if crouching_now else 80)
def _attack_range_rect(x, y, direction, kind, char=None, barehand=False):
    spec = ATTACKS.get(kind)
    if spec is None:
        return None
    if kind == "dive_kick":
        return pygame.Rect(x + 30 if direction == 1 else x - 55, y + 35, 75, 55)
    reach = attack_reach(char, kind, barehand) if char else spec["reach"]
    ax = x + 50 if direction == 1 else x - reach
    return pygame.Rect(ax, y + spec["y"], reach, spec["h"])
def draw_barehand_aura(x, y, direction, attack_kind="", ticks=0):
    # kbtit素手: 両手の周りに赤いオーラ（拳を構えた位置、攻撃中は前拳が伸びる）
    pulse = 3 + int(2.5 * (1 + __import__("math").sin(ticks / 90.0)))
    extend = 30 if attack_kind in ("light_punch", "heavy_punch", "forward_punch", "air_punch") else 0
    for hx, hy, r in ((x + 25 + direction * (40 + extend), y + 30, 17 + pulse),
                      (x + 25 + direction * 18, y + 42, 13 + pulse)):
        glow = pygame.Surface((r * 2 + 8, r * 2 + 8), pygame.SRCALPHA)
        pygame.draw.circle(glow, (255, 30, 30, 70), (r + 4, r + 4), r)
        pygame.draw.circle(glow, (255, 70, 40, 110), (r + 4, r + 4), max(4, r - 7))
        pygame.draw.circle(glow, (255, 180, 120, 130), (r + 4, r + 4), max(3, r - 13))
        screen.blit(glow, (hx - r - 4, hy - r - 4))
def draw_hitbox_overlay():
    # 青=P1くらい判定 / 赤=P2くらい判定 / 黄=通常技の攻撃範囲 / 緑=飛び道具・必殺の判定
    g = globals()
    overlay = pygame.Surface((800, 450), pygame.SRCALPHA)
    def box(rect, color, width=2):
        if rect is not None:
            pygame.draw.rect(overlay, color + (70,), rect)
            pygame.draw.rect(overlay, color + (255,), rect, width)
    box(_body_rect(player_x, player_y, g.get("crouching", False)), (60, 170, 255), 3)
    box(_body_rect(enemy_x, enemy_y, g.get("enemy_crouching", False)), (255, 70, 80), 3)
    if attack_timer > 0:
        box(_attack_range_rect(player_x, player_y, facing, player_attack_kind,
                               player_char, g.get("katsuragi_barehand", False) or g.get("kbtit_barehand", False)), (255, 220, 40))
    if g.get("p2_attack_timer", 0) > 0:
        box(_attack_range_rect(enemy_x, enemy_y, -facing, g.get("p2_attack_kind", ""),
                               enemy_char, g.get("enemy_katsuragi_barehand", False) or g.get("enemy_kbtit_barehand", False)), (255, 220, 40))
    elif not two_player and g.get("enemy_attack_kind") in ATTACKS and g.get("enemy_timer", 0) >= params[difficulty]["interval"] - 12:
        # CPUの攻撃直前だけ範囲を出す（常時出すと画面がうるさいため）
        box(_attack_range_rect(enemy_x, enemy_y, -facing, enemy_attack_kind,
                               enemy_char, g.get("enemy_katsuragi_barehand", False) or g.get("enemy_kbtit_barehand", False)), (255, 160, 40))
    if curry_active:
        box(pygame.Rect(curry_x, curry_y, 30, 44), (80, 255, 140))
    if enemy_curry_active:
        box(pygame.Rect(enemy_curry_x, enemy_curry_y, 30, 44), (80, 255, 140))
    for ball in g.get("water_balls", []) + g.get("enemy_water_balls", []):
        if ball[3] == 0:
            box(pygame.Rect(ball[0] - 14, ball[1] - 14, 28, 28), (80, 255, 140))
    if g.get("mur_super_ball") is not None:
        b = mur_super_ball
        box(pygame.Rect(b[0] - 44, b[1] - 44, 88, 88), (80, 255, 140))
    if g.get("flag_timer", 0) > 0:
        box(pygame.Rect(player_x + 35 if facing == 1 else player_x - 125, player_y - 35, 140, 120), (80, 255, 140))
    if g.get("enemy_flag_timer", 0) > 0:
        edir = -facing
        box(pygame.Rect(enemy_x + 35 if edir == 1 else enemy_x - 125, enemy_y - 35, 140, 120), (80, 255, 140))
    if g.get("mur_sword_thrust_timer", 0) > 0:
        box(pygame.Rect(player_x + 55 if facing == 1 else player_x - 5 - MUR_SWORD_REACH, player_y - 38, MUR_SWORD_REACH, MUR_SWORD_HEIGHT), (80, 255, 140))
    if g.get("enemy_mur_sword_thrust_timer", 0) > 0:
        edir = -facing
        box(pygame.Rect(enemy_x + 55 if edir == 1 else enemy_x - 5 - MUR_SWORD_REACH, enemy_y - 38, MUR_SWORD_REACH, MUR_SWORD_HEIGHT), (80, 255, 140))
    for _sp in g.get("kbtit_super_spears", []):
        if not _sp[5]:
            box(pygame.Rect(_sp[0] - 11, _sp[1] - 72, 22, 144), (80, 255, 140))
    if g.get("komai_fire_timer", 0) > 0:
        box(pygame.Rect(player_x + 45 if facing == 1 else player_x - 245, player_y - 25, 250, 85), (80, 255, 140))
    if g.get("enemy_komai_fire_timer", 0) > 0:
        edir = -facing
        box(pygame.Rect(enemy_x + 45 if edir == 1 else enemy_x - 245, enemy_y - 25, 250, 85), (80, 255, 140))
    screen.blit(overlay, (0, 0))
    legend = move_small_font.render("判定表示  青:P1くらい判定  赤:P2くらい判定  黄:攻撃範囲  緑:飛び道具・必殺  F3でOFF", True, (255, 255, 255))
    blit_centered_fit(legend, 122)  # 疲労/捌きゲージ(y=100)と重ならない位置
def draw_invuln_indicator():
    # 無敵時間の目印。以前は体の周りの四角枠だったため、判定表示OFFでも
    # ヒットボックスが出ているように見えた。四角は判定表示ONの時だけにし、
    # OFF時は足元の柔らかい光だけにする。
    ticks = pygame.time.get_ticks()
    if (ticks // 90) % 2 != 0:
        return
    g = globals()
    for timer_key, x, y, crouch_key in (("player_invuln_timer", player_x, player_y, "crouching"),
                                        ("enemy_invuln_timer", enemy_x, enemy_y, "enemy_crouching")):
        if g.get(timer_key, 0) <= 0:
            continue
        if show_hitboxes:
            pygame.draw.rect(screen, (120, 240, 255), _body_rect(x, y, g.get(crouch_key, False)).inflate(10, 10), 3)
        else:
            glow = pygame.Surface((86, 22), pygame.SRCALPHA)
            pygame.draw.ellipse(glow, (120, 240, 255, 95), glow.get_rect())
            pygame.draw.ellipse(glow, (220, 255, 255, 150), glow.get_rect().inflate(-28, -10))
            screen.blit(glow, (x - 18, y + 72))
announce_cache = {}
def announce_surface(text):
    # ROUND / FIGHT! / P1 WIN! 用: 炎グラデーション＋オレンジ発光＋暗赤の縁取り、少し傾ける
    if text in announce_cache:
        return announce_cache[text]
    pad = 14
    probe = announce_font.render(text, True, (255,255,255))
    w, h = probe.get_width(), probe.get_height()
    surf = pygame.Surface((w + pad*2, h + pad*2), pygame.SRCALPHA)
    glow = announce_font.render(text, True, (255,90,0))
    glow.set_alpha(90)
    for dx in range(-7, 8, 3):
        for dy in range(-7, 8, 3):
            if dx*dx + dy*dy <= 49:
                surf.blit(glow, (pad+dx, pad+dy))
    edge = announce_font.render(text, True, (70,5,0))
    for dx in range(-4, 5, 2):
        for dy in range(-4, 5, 2):
            if dx or dy:
                surf.blit(edge, (pad+dx, pad+dy))
    # 上は白黄、下は炎オレンジの縦グラデーション（帯ごとに色を変えて貼る）
    bands = [(255,255,225), (255,235,110), (255,190,30), (255,120,10), (240,60,0)]
    band_h = max(1, h // len(bands))
    for i, color in enumerate(bands):
        y0 = i * band_h
        y1 = h if i == len(bands)-1 else (i+1) * band_h
        layer = announce_font.render(text, True, color)
        surf.blit(layer, (pad, pad+y0), pygame.Rect(0, y0, w, y1-y0))
    surf = pygame.transform.rotate(surf, 2)
    if surf.get_width() > 760:
        scale = 760 / surf.get_width()
        surf = pygame.transform.smoothscale(surf, (760, max(1, int(surf.get_height()*scale))))
    announce_cache[text] = surf
    return surf
characters = ["black_jacket", "blue_suit", "long_coat", "white_tshirt", "blue_glasses", "beige_coat", "gray_hoodie", "katana", "spear", "gym"]
poses = ["idle","idle2","idle3","idle4","idle5","idle6","idle7","walk","walk2","walk3","walk4","walk5","walk6","walk7","jump","jump_kick","crouch","crouch_mid","crouch_punch","crouch_punch_mid","crouch_kick","crouch_kick_mid","punch_windup","punch","punch_recover","kick_windup","kick","kick_recover","guard","guard_hit","guard_hit_mid","hit","hit_mid","hit_heavy","ko","curry","curry_windup","curry_follow","dash","dash_mid","punch_seq1","punch_seq2","punch_seq3","punch_seq4","punch_seq5","punch_seq6","punch_seq7","punch_seq8","kick_seq1","kick_seq2","kick_seq3","kick_seq4","kick_seq5","kick_seq6","kick_seq7","kick_seq8","uppercut","heavy_punch","heavy_kick","air_punch","step_punch","step_kick"]
# キャラ別フォルダ: characters/KOMAI/sprites/ など。無ければ旧 sprites_aligned/ を使う
char_folders = {"black_jacket": "KOMAI", "blue_suit": "YAJU", "long_coat": "KMR",
                "white_tshirt": "MUR", "blue_glasses": "Shankh", "beige_coat": "GT",
                "gray_hoodie": "GAKInoShankh", "katana": "Katsuragi", "spear": "kbtit", "gym": "Hideshi"}
def sprite_path(char, filename):
    new_path = os.path.join("characters", char_folders[char], "sprites", filename)
    if os.path.exists(new_path):
        return new_path
    return os.path.join("sprites_aligned", char, filename)
sprites = {}
for char in characters:
    sprites[char] = {}
    for pose in poses:
        try:
            img = pygame.image.load(sprite_path(char, f"{pose}.png")).convert_alpha()
        except (pygame.error, FileNotFoundError):
            # 新ポーズ画像が無い旧zipでも起動できるよう既存ポーズで代用
            fallback = {"uppercut":"punch","heavy_punch":"punch","heavy_kick":"kick",
                        "air_punch":"punch","step_punch":"punch","step_kick":"kick"}.get(pose, "idle")
            img = pygame.image.load(sprite_path(char, f"{fallback}.png")).convert_alpha()
        sprites[char][pose] = pygame.transform.smoothscale(img, (308, 268))
# 2Pカラー: 写真の衣装色に合わせたパレット。敵側はいつもこの色で表示する
# (色相, 最低彩度, 明るさ倍率, 彩度のある部分だけ変えるか)
color_2p_palette = {
    "black_jacket": (140, 0.65, 1.5, False),   # KOMAI: 緑ジャケット/紫シャツ
    "blue_suit": (352, 0.70, 1.0, False),      # YAJU: 赤スーツ
    "long_coat": (350, 0.0, 1.0, True),        # KMR: 黒ロングコート/赤シャツ
    "white_tshirt": (222, 0.75, 0.45, False),  # MUR: 紺Tシャツ
    "blue_glasses": (272, 0.65, 1.4, False),   # Shankh: 紫ジャケット
    "beige_coat": (342, 0.70, 0.55, False),    # GT: バーガンディコート
    "katana": (212, 0.38, 2.7, False),         # 葛城: 黒Tシャツ→淡い青白（刀の銀は保持）
    "spear": (265, 0.75, 1.25, False),         # kbtit 2P: 紫の網シャツ（槍の銀は保持）
    "gym": (0, 0.72, 1.05, False),             # ひでし2P: 赤い体操服（刀の銀は保持）
}
color_2p_shift = {"gray_hoodie": 80}  # GAKInoShankhは従来通り
sprites_2p = {}
def make_2p_image(img, char, preserve_flag=False, preserve_blade=False, preserve_red=False, preserve_pale=False):
    import colorsys
    data = pygame.image.tobytes(img, "RGBA")
    pixels = [data[i:i+4] for i in range(0, len(data), 4)]
    cache = {}
    out = []
    for px in pixels:
        mapped = cache.get(px)
        if mapped is None:
            r, g, b, a = px
            if a == 0:
                mapped = px
            else:
                h, sat, v = colorsys.rgb_to_hsv(r/255, g/255, b/255)
                skin = 0.01 < h < 0.14 and 0.12 < sat < 0.92 and v > 0.25
                # インド国旗の色（サフラン・白・緑・紺のチャクラ）は2Pカラーでも変えない
                flag_color = preserve_flag and ((0.20 < h < 0.45 and sat > 0.35) or (0.05 < h < 0.13 and sat > 0.75 and v > 0.7) or (b > r + 30 and b > g + 20) or (sat < 0.12 and v > 0.85))
                blade_color = preserve_blade and sat < 0.38 and v > 0.5 and b >= r - 10
                red_color = preserve_red and r > 110 and r > g + 45 and r > b + 35
                # GTの煙(白)・ドラムの皮・音符(シアン)は2Pカラーでも変えない
                pale_color = preserve_pale and ((sat < 0.20 and v > 0.55) or b > r + 120)
                if skin or flag_color or blade_color or red_color or pale_color:
                    r2, g2, b2 = r/255, g/255, b/255
                elif char in color_2p_shift:
                    r2, g2, b2 = colorsys.hsv_to_rgb((h + color_2p_shift[char]/360.0) % 1.0, sat, v)
                else:
                    hue, min_sat, v_scale, only_sat = color_2p_palette[char]
                    if only_sat and sat < 0.25:
                        r2, g2, b2 = r/255, g/255, b/255
                    else:
                        r2, g2, b2 = colorsys.hsv_to_rgb(hue/360.0, max(sat, min_sat), min(1.0, v*v_scale))
                mapped = bytes((int(r2*255), int(g2*255), int(b2*255), a))
            cache[px] = mapped
        out.append(mapped)
    return pygame.image.frombytes(b"".join(out), img.get_size(), "RGBA").convert_alpha()
def get_2p_image(char, pose):
    if char not in sprites_2p:
        sprites_2p[char] = {}
    if pose not in sprites_2p[char]:
        sprites_2p[char][pose] = make_2p_image(sprites[char][pose], char,
                                               preserve_blade=(char in ("katana", "gym")),
                                               preserve_red=(char == "spear"))
    return sprites_2p[char][pose]
player_char = "blue_glasses"
enemy_char = "gray_hoodie"
walk_frames = []
try:
    for i in range(1, 51):
        img = pygame.image.load(sprite_path("blue_glasses", f"walk{i:02d}.png")).convert_alpha()
        walk_frames.append(pygame.transform.smoothscale(img, (308, 268)))
except (pygame.error, FileNotFoundError):
    walk_frames = []


# 歩きガード: ガード姿勢の上半身と歩きポーズの下半身を合成する（全キャラ共通）
guard_walk_cache = {}
def make_guard_walk_image(guard_img, walk_img, split_ratio=0.64):
    w, h = guard_img.get_size()
    split = int(h * split_ratio)
    feather = 14
    out = pygame.Surface((w, h), pygame.SRCALPHA)
    out.blit(walk_img, (0, split), pygame.Rect(0, split, w, h - split))
    upper = guard_img.subsurface((0, 0, w, split + feather)).copy()
    for y in range(split, split + feather):
        fade = 1.0 - (y - split + 1) / (feather + 1)
        for x in range(w):
            r, g, b, a = upper.get_at((x, y))
            if a:
                upper.set_at((x, y), (r, g, b, int(a * fade)))
    out.blit(upper, (0, 0))
    return out
def get_guard_walk_image(char, ticks, enemy=False):
    if not enemy and char == "blue_glasses" and walk_frames:
        index = (ticks // 80) % len(walk_frames)
        key = (char, "walk50", index, enemy)
        if key not in guard_walk_cache:
            guard_walk_cache[key] = make_guard_walk_image(sprites[char]["guard"], walk_frames[index])
        return guard_walk_cache[key]
    walk_pose = ["walk","walk2","walk3","walk4","walk5","walk6","walk7"][(ticks // 100) % 7]
    key = (char, walk_pose, enemy)
    if key not in guard_walk_cache:
        if enemy:
            guard_walk_cache[key] = make_guard_walk_image(get_2p_image(char, "guard"), get_2p_image(char, walk_pose), 0.70 if char == "gray_hoodie" else 0.64)
        else:
            guard_walk_cache[key] = make_guard_walk_image(sprites[char]["guard"], sprites[char][walk_pose], 0.70 if char == "gray_hoodie" else 0.64)
    return guard_walk_cache[key]

def draw_curry_burst(cx, cy, direction, purple=False):
    # カレーライスの皿が飛ぶ: 白い皿＋ご飯の山＋カレールー。P2は紫カレー
    import math
    t = pygame.time.get_ticks() // 90
    if purple:
        dark, main, light, gloss = (52,14,84), (108,36,152), (162,88,208), (232,200,255)
        carrot, potato, pea = (255,130,205), (220,200,255), (96,232,196)
    else:
        dark, main, light, gloss = (84,38,6), (150,78,18), (204,122,34), (255,206,110)
        carrot, potato, pea = (240,112,30), (236,204,138), (88,164,64)
    # 尾: ルーのしずく
    for i, (back, r) in enumerate(((15,3),(21,2),(26,2))):
        wobble = math.sin(t * 1.3 + i * 1.7) * 2
        pygame.draw.circle(screen, main if i == 0 else light,
                           (int(cx - direction * back), int(cy + 4 + wobble)), r)
    # 皿を別サーフェスに描いて少し傾ける（右向き基準）
    surf = pygame.Surface((96, 60), pygame.SRCALPHA)
    # 皿の影と縁
    pygame.draw.ellipse(surf, (40,40,55,120), (6, 34, 84, 20))
    pygame.draw.ellipse(surf, (70,80,100), (4, 28, 88, 24))
    pygame.draw.ellipse(surf, (245,248,252), (6, 26, 84, 24))
    pygame.draw.ellipse(surf, (205,218,232), (14, 29, 68, 17))
    # ご飯の山（左半分、白い粒感）
    for (rx, ry, rr) in ((30,28,16),(40,24,15),(24,32,12),(44,30,12)):
        pygame.draw.circle(surf, (255,252,240), (rx, ry), rr)
    pygame.draw.ellipse(surf, (255,252,240), (12, 20, 42, 24))
    for (rx, ry) in ((22,28),(30,24),(38,28),(27,34),(44,34),(34,20)):
        pygame.draw.ellipse(surf, (232,226,205), (rx, ry, 7, 4))
    # カレールー（右半分を覆う）
    pygame.draw.ellipse(surf, dark, (42, 18, 44, 28))
    pygame.draw.ellipse(surf, main, (42, 16, 44, 28))
    pygame.draw.ellipse(surf, light, (50, 18, 30, 16))
    pygame.draw.ellipse(surf, gloss, (56, 20, 16, 6))
    # ルーがご飯側へ少し垂れる
    pygame.draw.ellipse(surf, main, (38, 26, 16, 12))
    # 具材
    pygame.draw.polygon(surf, carrot, [(62,26),(71,30),(63,36),(56,31)])
    pygame.draw.polygon(surf, potato, [(50,34),(58,32),(60,39),(51,40)])
    pygame.draw.circle(surf, pea, (76, 34), 4)
    pygame.draw.circle(surf, dark, (76, 34), 4, 1)
    # 最初のカレーバースト（約30px）と同じくらいの大きさに縮小
    surf = pygame.transform.smoothscale(surf, (38, 24))
    if direction < 0:
        surf = pygame.transform.flip(surf, True, False)
    angle = math.sin(t * 1.2) * 7 * direction
    surf = pygame.transform.rotate(surf, angle)
    screen.blit(surf, (cx - surf.get_width() // 2, cy - surf.get_height() // 2))

# --- Shankh固有スキル用画像（characters/Shankh/skills/、無ければ図形で代用） ---
shankh_skill_sprites = {}
shankh_skill_effects = {}
for _name in ("mouth_curry", "parry", "flag_attack", "flag_attack_swing", "flag_attack_slam", "curry_fist"):
    _path = os.path.join("characters", "Shankh", "skills", _name + ".png")
    if os.path.exists(_path):
        _img = pygame.image.load(_path).convert_alpha()
        # フラッグ3ポーズは旗込みの大きいキャンバス(512x448)なので原寸保持、それ以外は従来サイズ
        shankh_skill_sprites[_name] = _img if _name.startswith("flag_attack") else pygame.transform.smoothscale(_img, (308, 268))
enemy_skill_sprite_cache = {}
def get_enemy_skill_image(name):
    # 敵Shankhの固有スキル画像も2Pカラーで表示する
    if name not in enemy_skill_sprite_cache:
        enemy_skill_sprite_cache[name] = make_2p_image(shankh_skill_sprites[name], "blue_glasses", preserve_flag=name.startswith("flag_attack"))
    return enemy_skill_sprite_cache[name]
def flag_pose_name(timer):
    # 両手で頭上に振りかぶる→振り下ろす→地面へ叩きつける（全42フレーム）
    if timer > 26:
        return "flag_attack"
    if timer > 16:
        return "flag_attack_swing"
    return "flag_attack_slam"
for _name in ("flag_attack_effect", "parry_effect", "curry_fist_aura", "curry_drop", "mouth_curry_effect"):
    _path = os.path.join("characters", "Shankh", "skills", _name + ".png")
    if os.path.exists(_path):
        shankh_skill_effects[_name] = pygame.image.load(_path).convert_alpha()

# --- MUR固有スキル用エフェクト画像（characters/MUR/skills/、無ければ図形で代用） ---
mur_skill_effects = {}
mur_skill_sprites = {}
for _name in ("arm_sword_windup", "arm_sword_swing", "arm_sword_slam"):
    _path = os.path.join("characters", "MUR", "skills", _name + ".png")
    if os.path.exists(_path):
        mur_skill_sprites[_name] = pygame.image.load(_path).convert_alpha()
enemy_mur_skill_cache = {}
def get_enemy_mur_skill_image(name):
    if name not in enemy_mur_skill_cache:
        enemy_mur_skill_cache[name] = make_2p_image(mur_skill_sprites[name], "white_tshirt", preserve_blade=True)
    return enemy_mur_skill_cache[name]
def arm_sword_pose_name(timer):
    # 腕から剣を生やして振りかぶる→振り回す→振り下ろす（全42フレーム）
    if timer > 28:
        return "arm_sword_windup"
    if timer > 14:
        return "arm_sword_swing"
    return "arm_sword_slam"
for _name in ("water_ball", "water_ball_2p", "giant_ball", "giant_ball_2p", "sword", "arm_blade", "barrier", "grab_spark"):
    _path = os.path.join("characters", "MUR", "skills", _name + ".png")
    if os.path.exists(_path):
        mur_skill_effects[_name] = pygame.image.load(_path).convert_alpha()

# --- KOMAI固有スキル用画像（characters/KOMAI/skills/、無ければ既存ポーズで代用） ---
komai_skill_sprites = {}
for _name in ("charge", "charge2", "cola", "counter", "breathless", "shoulder_tackle", "shoulder_tackle2", "koma_fire"):
    _path = os.path.join("characters", "KOMAI", "skills", _name + ".png")
    if os.path.exists(_path):
        komai_skill_sprites[_name] = pygame.image.load(_path).convert_alpha()
enemy_komai_skill_cache = {}
def get_enemy_komai_skill_image(name):
    # 敵KOMAIも2Pカラー。ただしコーラ缶の赤はそのまま
    if name not in enemy_komai_skill_cache:
        enemy_komai_skill_cache[name] = make_2p_image(komai_skill_sprites[name], "black_jacket", preserve_red=True)
    return enemy_komai_skill_cache[name]

# --- GT固有スキル用画像（characters/GT/skills/、無ければ既存ポーズで代用） ---
gt_skill_sprites = {}
for _name in ("drill", "drum", "dropkick", "clone"):
    _path = os.path.join("characters", "GT", "skills", _name + ".png")
    if os.path.exists(_path):
        gt_skill_sprites[_name] = pygame.image.load(_path).convert_alpha()
enemy_gt_skill_cache = {}
def get_enemy_gt_skill_image(name):
    # 敵GTも2Pカラー。ただしドラムの赤と煙の白はそのまま
    if name not in enemy_gt_skill_cache:
        enemy_gt_skill_cache[name] = make_2p_image(gt_skill_sprites[name], "beige_coat", preserve_red=True, preserve_pale=True)
    return enemy_gt_skill_cache[name]

# --- KMR固有スキル用画像（characters/KMR/skills/、無ければ既存ポーズで代用） ---
kmr_skill_sprites = {}
for _name in ("lightning", "barrage"):
    _path = os.path.join("characters", "KMR", "skills", _name + ".png")
    if os.path.exists(_path):
        kmr_skill_sprites[_name] = pygame.image.load(_path).convert_alpha()
enemy_kmr_skill_cache = {}
def get_enemy_kmr_skill_image(name):
    # 敵KMRも2Pカラー。ただし稲妻の青白い火花はそのまま
    if name not in enemy_kmr_skill_cache:
        enemy_kmr_skill_cache[name] = make_2p_image(kmr_skill_sprites[name], "long_coat", preserve_pale=True)
    return enemy_kmr_skill_cache[name]

# --- YAJU固有スキル用画像（characters/YAJU/skills/、無ければ既存ポーズで代用） ---
yaju_skill_sprites = {}
for _name in ("beast", "beast_attack", "ice_tea",
              "beast_idle1", "beast_idle2", "beast_idle3",
              "beast_walk1", "beast_walk2", "beast_walk3", "beast_walk4", "beast_dash",
              "beast_jump", "beast_air_punch", "beast_jump_kick", "beast_dive_kick",
              "beast_crouch", "beast_crouch_punch", "beast_crouch_kick", "beast_guard",
              "beast_punch_windup", "beast_punch", "beast_punch_recover",
              "beast_kick_windup", "beast_kick", "beast_kick_recover",
              "beast_heavy_punch", "beast_heavy_kick", "beast_uppercut",
              "beast_step_punch", "beast_step_kick", "beast_curry",
              "beast_hit", "beast_hit_heavy", "beast_ko", "beast_guard_hit"):
    _path = os.path.join("characters", "YAJU", "skills", _name + ".png")
    if os.path.exists(_path):
        yaju_skill_sprites[_name] = pygame.image.load(_path).convert_alpha()
enemy_yaju_skill_cache = {}
def get_enemy_yaju_skill_image(name):
    # 敵YAJUも2Pカラー（赤スーツ）。ただし炎・赤い目・アイスティーの色はそのまま
    if name not in enemy_yaju_skill_cache:
        enemy_yaju_skill_cache[name] = make_2p_image(yaju_skill_sprites[name], "blue_suit", preserve_red=True, preserve_pale=True)
    return enemy_yaju_skill_cache[name]

# --- 葛城固有スキル用画像（characters/Katsuragi/skills/、無ければ既存ポーズで代用） ---
katsuragi_skill_sprites = {}
for _name in ("barehand_idle", "barehand_walk", "barehand_punch", "barehand_kick",
              "barehand_guard", "barehand_crouch", "mikiri", "plant_sword",
              "pickup_sword", "super_charge", "super_dash", "sword_planted",
              "slash_effect"):
    _path = os.path.join("characters", "Katsuragi", "skills", _name + ".png")
    if os.path.exists(_path):
        katsuragi_skill_sprites[_name] = pygame.image.load(_path).convert_alpha()
enemy_katsuragi_skill_cache = {}
def get_enemy_katsuragi_skill_image(name):
    # 敵葛城も2Pカラー。ただし刀の銀色はそのまま
    if name not in enemy_katsuragi_skill_cache:
        enemy_katsuragi_skill_cache[name] = make_2p_image(katsuragi_skill_sprites[name], "katana", preserve_blade=True)
    return enemy_katsuragi_skill_cache[name]
def draw_slash_wave(cx, cy, direction, purple=False):
    # 葛城の斬撃波（飛び道具キー）。P2は紫がかった斬撃
    img = katsuragi_skill_sprites.get("slash_effect")
    if img is not None:
        wave = pygame.transform.smoothscale(img, (76, 64))
        if direction < 0:
            wave = pygame.transform.flip(wave, True, False)
        screen.blit(wave, (cx - 38, cy - 32))
        return
    col = (205, 150, 255) if purple else (190, 235, 255)
    for r, w in ((30, 7), (22, 5), (14, 4)):
        rect = pygame.Rect(cx - r, cy - r, r * 2, r * 2)
        if direction > 0:
            pygame.draw.arc(screen, col, rect, -1.25, 1.25, w)
        else:
            pygame.draw.arc(screen, col, rect, 1.89, 4.39, w)

# --- kbtit固有スキル用画像（characters/kbtit/skills/、無ければ既存ポーズで代用） ---
kbtit_skill_sprites = {}
_kbtit_barehand_names = tuple("barehand_" + _p for _p in poses) + (
    "barehand_victory", "barehand_plant_spear", "barehand_pickup_spear",
    "barehand_throw_follow", "barehand_black_flash")
for _name in ("throw_windup", "throw_release", "spin1", "spin2", "spin3", "victory",
              "goddess1", "goddess2", "goddess3", "goddess4", "heavy_windup", "heavy_slam",
              "spear_red", "spear_gold") + _kbtit_barehand_names:
    _path = os.path.join("characters", "kbtit", "skills", _name + ".png")
    if os.path.exists(_path):
        kbtit_skill_sprites[_name] = pygame.image.load(_path).convert_alpha()
enemy_kbtit_skill_cache = {}
def get_enemy_kbtit_skill_image(name):
    if name not in enemy_kbtit_skill_cache:
        enemy_kbtit_skill_cache[name] = make_2p_image(kbtit_skill_sprites[name], "spear", preserve_blade=True, preserve_pale=True, preserve_red=True)
    return enemy_kbtit_skill_cache[name]
def kbtit_barehand_pose_name(pose, attack_kind="", plant_timer=0, plant_pending=""):
    # 槍投げ後・槍を突き刺した後の素手ポーズ（葛城の素手モードと同じく拳の構え）
    if plant_timer > 0:
        return "barehand_plant_spear" if plant_pending == "plant" else "barehand_pickup_spear"
    if attack_kind == "kbtit_throw":
        return "barehand_throw_follow"
    if pose.startswith("curry"):
        pose = "punch" if pose == "curry" else "idle"
    name = "barehand_" + pose
    return name if name in kbtit_skill_sprites else "barehand_idle"
_spear_img_cache = {}
def _spear_image(sacred, length):
    name = "spear_gold" if sacred else "spear_red"
    img = kbtit_skill_sprites.get(name)
    if img is None:
        return None
    key = (name, length)
    if key not in _spear_img_cache:
        w = max(6, int(img.get_width() * length / img.get_height()))
        _spear_img_cache[key] = pygame.transform.smoothscale(img, (w, length))
    return _spear_img_cache[key]
def draw_spear_projectile(cx, cy, direction, sacred=False, vertical=False):
    # 槍そのもの（赤槍の切り抜き画像。超必殺は金色版）。横向き飛翔 / 縦向き落下
    if sacred:
        glow = pygame.Surface((150, 150), pygame.SRCALPHA)
        pygame.draw.circle(glow, (255, 220, 110, 70), (75, 75), 62)
        screen.blit(glow, (cx - 75, cy - 75))
    img = _spear_image(sacred, 150 if vertical else 140)
    if img is not None:
        if vertical:
            # 穂先を下に向けて落下
            rot = pygame.transform.rotate(img, 180)
            screen.blit(rot, rot.get_rect(center=(cx, cy)))
        else:
            # 穂先を進行方向へ（右向きは-90度回転、左向きは+90度）
            rot = pygame.transform.rotate(img, -90 if direction > 0 else 90)
            screen.blit(rot, rot.get_rect(center=(cx, cy)))
        return
    shaft = (255, 215, 90) if sacred else (210, 35, 35)
    head = (255, 245, 190) if sacred else (235, 60, 55)
    if vertical:
        pygame.draw.line(screen, shaft, (cx, cy - 62), (cx, cy + 34), 6)
        pygame.draw.polygon(screen, head, [(cx, cy + 58), (cx - 11, cy + 28), (cx + 11, cy + 28)])
    else:
        pygame.draw.line(screen, shaft, (cx - 58 * direction, cy), (cx + 34 * direction, cy), 6)
        pygame.draw.polygon(screen, head, [(cx + 62 * direction, cy), (cx + 30 * direction, cy - 11), (cx + 30 * direction, cy + 11)])
def draw_stuck_spear(cx, sacred=False):
    # 地面に突き刺さった赤槍（斜め、穂先が地面側）
    img = _spear_image(sacred, 130)
    if img is not None:
        rot = pygame.transform.rotate(img, 155)
        screen.blit(rot, rot.get_rect(center=(cx - 12, 330)))
        return
    shaft = (255, 215, 90) if sacred else (210, 35, 35)
    pygame.draw.line(screen, shaft, (cx - 34, 282), (cx + 8, 382), 6)
    pygame.draw.polygon(screen, shaft, [(cx + 14, 392), (cx - 2, 368), (cx + 16, 366)])
def draw_kbtit_spin_effect(cx, cy, spin_timer, direction=1):
    # 槍大回転のアニメーション: 赤槍そのものが体の周りを高速回転し、
    # 残像（薄い槍2本）と風の弧が追いかける。spin_timerは150→0で減る。
    import math as _math
    elapsed = max(0, 150 - spin_timer)
    angle = direction * elapsed * 30  # 1フレーム30度＝12フレームで1回転
    # 風の弧（回転方向へ流れる金色の弧3本）
    arc_surf = pygame.Surface((240, 150), pygame.SRCALPHA)
    for i in range(3):
        start = _math.radians((angle * 1.0 + i * 120) % 360)
        rect = pygame.Rect(8 + i * 7, 10 + i * 6, 224 - i * 14, 130 - i * 12)
        pygame.draw.arc(arc_surf, (255, 205, 90, 150 - i * 35), rect,
                        start, start + 1.9, 5 - i)
        pygame.draw.arc(arc_surf, (255, 70, 55, 110 - i * 25), rect.inflate(-10, -8),
                        start + 0.35, start + 1.6, 3)
    screen.blit(arc_surf, (cx - 120, cy - 75))
    # 回転する赤槍（残像→本体の順に描く）
    img = _spear_image(False, 215)
    for back, alpha in ((75, 55), (38, 105), (0, 255)):
        rot_angle = angle - direction * back
        if img is not None:
            rot = pygame.transform.rotate(img, rot_angle)
            if alpha < 255:
                rot = rot.copy(); rot.set_alpha(alpha)
            screen.blit(rot, rot.get_rect(center=(cx, cy)))
        else:
            rad = _math.radians(90 - rot_angle)
            dx, dy = _math.cos(rad) * 105, -_math.sin(rad) * 105
            col = (235, 55, 50) if alpha == 255 else (150, 45, 45)
            pygame.draw.line(screen, col, (cx - dx, cy - dy), (cx + dx, cy + dy), 6)
            pygame.draw.polygon(screen, col, [(cx + dx * 1.18, cy + dy * 1.18),
                                             (cx + dx - dy * 0.12, cy + dy + dx * 0.12),
                                             (cx + dx + dy * 0.12, cy + dy - dx * 0.12)])
    # 回転中心の閃光
    pygame.draw.circle(screen, (255, 235, 170), (cx, cy), 7)
    pygame.draw.circle(screen, (255, 90, 60), (cx, cy), 11, 3)

# --- ひでし固有スキル用画像（characters/Hideshi/skills/ 怒りモード姿） ---
hideshi_skill_sprites = {}
for _name in ("rage_idle", "rage_idle2", "rage_walk", "rage_dash", "rage_jump", "rage_crouch",
              "rage_guard", "rage_hit", "rage_hit_heavy", "rage_ko", "rage_air", "rage_victory",
              "rage_punch_windup", "rage_punch", "rage_punch_recover", "rage_kick",
              "rage_heavy_windup", "rage_heavy_punch", "rage_heavy_kick", "rage_crouch_punch",
              "rage_crouch_kick", "rage_uppercut", "rage_step_punch", "rage_super",
              "buster", "rage_transform"):
    _path = os.path.join("characters", "Hideshi", "skills", _name + ".png")
    if os.path.exists(_path):
        hideshi_skill_sprites[_name] = pygame.image.load(_path).convert_alpha()
enemy_hideshi_skill_cache = {}
def get_enemy_hideshi_skill_image(name):
    if name not in enemy_hideshi_skill_cache:
        enemy_hideshi_skill_cache[name] = make_2p_image(hideshi_skill_sprites[name], "gym", preserve_blade=True)
    return enemy_hideshi_skill_cache[name]

def beast_pose_for(pose, ticks, attack_kind=""):
    # ビースト化中は全ポーズ（待機・歩き・ジャンプ・しゃがみ・攻撃・ガード・被弾・KO・カレー）を獣姿にする
    if pose.startswith("idle"):
        return ("beast_idle1", "beast_idle2", "beast_idle1", "beast_idle3")[(ticks // 180) % 4]
    if pose.startswith("walk"):
        return ("beast_walk1", "beast_walk2", "beast_walk3", "beast_walk4")[(ticks // 110) % 4]
    if pose.startswith("dash"):
        return "beast_dash"
    if pose == "jump":
        return "beast_jump"
    if pose == "jump_kick":
        return "beast_dive_kick" if attack_kind == "dive_kick" else "beast_jump_kick"
    if pose.startswith("crouch_punch"):
        return "beast_crouch_punch"
    if pose.startswith("crouch_kick"):
        return "beast_crouch_kick"
    if pose.startswith("crouch"):
        return "beast_crouch"
    if pose.startswith("guard_hit"):
        return "beast_guard_hit"
    if pose == "guard":
        return "beast_guard"
    if pose == "ko":
        return "beast_ko"
    if pose == "hit_heavy":
        return "beast_hit_heavy"
    if pose.startswith("hit"):
        return "beast_hit"
    if pose.startswith("curry"):
        return "beast_curry"
    if pose.startswith("punch_seq"):
        _n = int(pose[-1])
        return "beast_punch_windup" if _n <= 2 else "beast_punch" if _n <= 5 else "beast_punch_recover"
    if pose.startswith("kick_seq"):
        _n = int(pose[-1])
        return "beast_kick_windup" if _n <= 2 else "beast_kick" if _n <= 5 else "beast_kick_recover"
    _map = {"punch": "beast_punch", "punch_windup": "beast_punch_windup", "punch_recover": "beast_punch_recover",
            "kick": "beast_kick", "kick_windup": "beast_kick_windup", "kick_recover": "beast_kick_recover",
            "heavy_punch": "beast_heavy_punch", "heavy_kick": "beast_heavy_kick", "uppercut": "beast_uppercut",
            "air_punch": "beast_air_punch", "step_punch": "beast_step_punch", "step_kick": "beast_step_kick"}
    return _map.get(pose, "beast_idle1")

def beast_fallback_pose(beast_pose):
    # 専用画像が無い環境での代用（通常ポーズ）
    for _key in ("ko", "guard", "crouch", "jump", "kick", "punch", "curry", "hit"):
        if _key in beast_pose:
            return _key
    return "dash"

def draw_water_ball(cx, cy, radius, enemy=False, giant=False):
    # 便乗バーストの水玉 / 超必殺の巨大弾。P2は紫寄りの水色
    import math
    name = ("giant_ball" if giant else "water_ball") + ("_2p" if enemy else "")
    img = mur_skill_effects.get(name)
    if img is not None:
        size = radius * 2
        img = pygame.transform.smoothscale(img, (size, size))
        img = pygame.transform.rotate(img, (pygame.time.get_ticks() // 30) % 360 * (1 if giant else 2))
        screen.blit(img, (cx - img.get_width() // 2, cy - img.get_height() // 2))
        return
    if enemy:
        dark, main, light, gloss = (35,20,110), (95,55,205), (155,120,255), (235,225,255)
    else:
        dark, main, light, gloss = (10,60,140), (30,140,235), (110,205,255), (240,252,255)
    pygame.draw.circle(screen, dark, (int(cx), int(cy)), radius)
    pygame.draw.circle(screen, main, (int(cx), int(cy)), max(2, radius - 3))
    pygame.draw.circle(screen, light, (int(cx - radius*0.25), int(cy - radius*0.25)), max(2, int(radius*0.62)))
    pygame.draw.ellipse(screen, gloss, (cx - radius*0.55, cy - radius*0.72, radius*0.55, radius*0.30))
    t = pygame.time.get_ticks() // 70
    for i in range(5 if giant else 3):
        ang = math.radians(t * 24 + i * (72 if giant else 120))
        dx, dy = math.cos(ang) * radius * 0.72, math.sin(ang) * radius * 0.72
        pygame.draw.circle(screen, light, (int(cx + dx), int(cy + dy)), max(2, radius // 7))
    if giant:
        pygame.draw.circle(screen, gloss, (int(cx), int(cy)), radius, 4)
        pygame.draw.circle(screen, light, (int(cx), int(cy)), max(4, int(radius*0.78)), 3)

def draw_mur_sword(cx, cy, direction, thrust=False):
    # ぶち込んでやるぜ！の代用表示（専用ポーズ画像が無い時だけ、一振りの間だけ描く）。
    # 持続状態はない。振り回し・斬撃弧・残像は付けない（変な振り物に見えるため）。
    # cx,cyは前腕の位置。刃の根元を腕の中に埋めて、腕から生えて見せる。
    import math
    bob = math.sin(pygame.time.get_ticks() / 280.0) * 2.0  # 呼吸程度の上下だけ
    root_x = cx - direction * 24          # 根元は前腕の中
    root_y = cy + bob
    tip_x = cx + direction * 188          # 長い射程（判定185とほぼ同じ）
    tip_y = cy - 10 + bob                 # 少し上向きで固定
    # 刃の太さ方向（刃に垂直）
    dx, dy = tip_x - root_x, tip_y - root_y
    length = math.hypot(dx, dy)
    px, py = -dy / length, dx / length
    def pt(t, w):
        return (root_x + dx * t + px * w, root_y + dy * t + py * w)
    # 入口の小さな発光（腕から生えている部分だけ）
    glow = pygame.Surface((44, 44), pygame.SRCALPHA)
    pygame.draw.circle(glow, (140, 220, 255, 45), (22, 22), 12)
    pygame.draw.circle(glow, (220, 250, 255, 110), (22, 22), 7)
    screen.blit(glow, (cx - 22, cy - 22 + bob))
    # 刃本体: 根元太く先細り。輪郭→鋼→刃先ハイライトの3層だけ
    outline = [pt(0, 11), pt(0.72, 6), (tip_x, tip_y), pt(0.72, -6), pt(0, -11)]
    pygame.draw.polygon(screen, (70, 105, 145), outline)
    steel = [pt(0, 8.5), pt(0.72, 4.5), (tip_x - direction * 4, tip_y), pt(0.72, -4.5), pt(0, -8.5)]
    pygame.draw.polygon(screen, (215, 235, 250), steel)
    pygame.draw.line(screen, (255, 255, 255), pt(0.04, 2), pt(0.9, 0.5), 2)
    pygame.draw.line(screen, (120, 200, 245), pt(0.04, -4), pt(0.82, -1.5), 2)

def draw_mur_barrier(char_x, char_y, enemy=False):
    # おっそうだな: 飛び道具無効バリア
    pulse = 3 * abs(((pygame.time.get_ticks() // 120) % 2) - 0.5) * 2
    img = mur_skill_effects.get("barrier")
    if img is not None:
        size = int(150 + pulse * 4)
        img = pygame.transform.smoothscale(img, (size, size))
        img.set_alpha(190)
        screen.blit(img, (char_x + 25 - size // 2, char_y + 28 - size // 2))
        return
    col = (170,130,255) if enemy else (90,200,255)
    surf = pygame.Surface((160, 190), pygame.SRCALPHA)
    pygame.draw.ellipse(surf, col + (42,), (5, 5, 150, 180))
    pygame.draw.ellipse(surf, col + (215,), (5, 5, 150, 180), 4)
    pygame.draw.ellipse(surf, (255,255,255,150), (22, 16, 70, 90), 3)
    screen.blit(surf, (char_x - 55, char_y - 67))

def draw_lightning_cloud(cx, cy, charging=True):
    # 稲妻の予兆: 相手の頭上に黒雲が集まる（ジャンプでもしゃがみでもよけられない）
    import math
    t = pygame.time.get_ticks() // 70
    for i, (dx, dy, r) in enumerate(((-46, 4, 30), (-18, -8, 38), (16, -10, 40), (46, 4, 30), (0, 8, 36))):
        bob = math.sin(t * 1.4 + i * 1.9) * 3
        pygame.draw.circle(screen, (54, 56, 84), (int(cx + dx), int(cy + dy + bob)), r)
        pygame.draw.circle(screen, (104, 110, 150), (int(cx + dx - 6), int(cy + dy - 8 + bob)), int(r * 0.62))
        pygame.draw.arc(screen, (165, 190, 235), (int(cx + dx - r), int(cy + dy + bob - r), r * 2, r * 2), 3.4, 5.9, 3)
    if charging:
        # 雲の中でパチパチ光る
        for i in range(4):
            sx = cx - 42 + ((t * 37 + i * 29) % 84)
            sy = cy - 6 + ((t * 23 + i * 17) % 22)
            pygame.draw.line(screen, (170, 225, 255), (sx, sy), (sx + 7, sy + 9), 2)
            pygame.draw.line(screen, (255, 255, 255), (sx + 7, sy + 9), (sx + 2, sy + 15), 2)

def draw_lightning_bolt(cx, top_y, bottom_y):
    # 空から相手へ落ちる稲妻（ギザギザの本線＋枝＋着弾の閃光）
    import random as _rnd
    rng = _rnd.Random(pygame.time.get_ticks() // 45)
    pts = [(cx, top_y)]
    y = top_y
    x = cx
    while y < bottom_y - 26:
        y += rng.randint(22, 40)
        x = cx + rng.randint(-17, 17)
        pts.append((x, min(y, bottom_y)))
    pts.append((cx, bottom_y))
    # 発光の太い下地→青→白芯
    pygame.draw.lines(screen, (70, 130, 255), False, pts, 13)
    pygame.draw.lines(screen, (140, 205, 255), False, pts, 7)
    pygame.draw.lines(screen, (255, 255, 255), False, pts, 3)
    # 枝
    for i in range(1, len(pts) - 1, 2):
        bx, by = pts[i]
        d = 1 if i % 4 == 1 else -1
        pygame.draw.lines(screen, (150, 215, 255), False,
                          [(bx, by), (bx + d * rng.randint(18, 34), by + rng.randint(16, 30)),
                           (bx + d * rng.randint(30, 52), by + rng.randint(34, 54))], 3)
    # 着弾点の閃光と地面の火花
    flash = pygame.Surface((130, 130), pygame.SRCALPHA)
    pygame.draw.circle(flash, (160, 220, 255, 110), (65, 65), 58)
    pygame.draw.circle(flash, (255, 255, 255, 170), (65, 65), 30)
    screen.blit(flash, (cx - 65, bottom_y - 78))
    for i in range(7):
        ang = rng.uniform(-2.8, -0.3)
        ln = rng.randint(24, 58)
        import math
        pygame.draw.line(screen, (190, 235, 255), (cx, bottom_y),
                         (cx + math.cos(ang) * ln, bottom_y + math.sin(ang) * ln * 0.6), 3)

KBTIT_DAMAGE = {  # kbtit槍モード: 弱攻撃はとにかく弱い、強攻撃は強い（攻撃頻度が遅い分、全体に少し火力増）
    "light_punch": 4, "light_kick": 5, "crouch_punch": 3, "crouch_kick": 5,
    "forward_punch": 5, "forward_kick": 6, "air_punch": 4, "jump_kick": 6, "dive_kick": 7,
    "heavy_punch": 38, "heavy_kick": 44, "back_punch": 22, "back_kick": 20}
KBTIT_BAREHAND_DAMAGE = {  # kbtit素手: 弱攻撃は強め、強攻撃は控えめ（速い・射程短い・黒閃3%）
    "light_punch": 9, "light_kick": 11, "crouch_punch": 7, "crouch_kick": 10,
    "forward_punch": 10, "forward_kick": 12, "air_punch": 8, "jump_kick": 11, "dive_kick": 12,
    "heavy_punch": 24, "heavy_kick": 28, "back_punch": 16, "back_kick": 15}
def player_damage(base, kind=None):
    # GAKInoShankhは攻撃力0（カレーバーストも0。捌き10回成功の超必殺だけ例外）
    if player_char == "gray_hoodie":
        return 0
    # カレー拳強化中は攻撃力1.5倍（5秒）。MURは攻撃力1.2倍。KOMAIは一撃が重い代わり遅い（1.6倍）
    # KMRは攻撃力高め・発生は普通（1.35倍）。YAJUビースト化中は攻撃力絶大（2倍）
    if player_char == "blue_suit" and yaju_beast:
        return max(1, int(round(base * YAJU_BEAST_DAMAGE_MULT)))
    if curry_fist_timer > 0:
        return int(round(base * 1.5))
    if player_char == "long_coat":
        return max(1, int(round(base * KMR_DAMAGE_MULT)))
    if player_char == "white_tshirt":
        return max(1, int(round(base * 1.2)))
    if player_char == "black_jacket":
        return max(1, int(round(base * 1.6)))
    if player_char == "katana":
        # 葛城: 刀モードは斬撃で1.05倍、素手は高火力1.3倍（速くて重い代わり射程が短い）
        return max(1, int(round(base * (1.3 if katsuragi_barehand else 1.05))))
    if player_char == "spear" and kind in KBTIT_DAMAGE:
        _tbl = KBTIT_BAREHAND_DAMAGE if kbtit_barehand else KBTIT_DAMAGE
        return _tbl[kind] if base > 5 else max(1, _tbl[kind] // 6)
    if player_char == "gym":
        # ひでし: 怒り前は低火力0.42倍、怒りモードは高火力1.9倍（4本刀）
        return max(1, int(round(base * (1.9 if hideshi_rage else 0.42))))
    return base

def enemy_damage(base, kind=None):
    # 敵GAKInoShankhも攻撃力0（カレーバーストも0）
    if enemy_char == "gray_hoodie":
        return 0
    # 敵のカレー拳強化中も攻撃力1.5倍（5秒）。敵MURも攻撃力1.2倍。敵KOMAIは1.6倍。敵KMRも1.35倍
    # 敵YAJUビースト化中は攻撃力2倍
    if enemy_char == "blue_suit" and enemy_yaju_beast:
        return max(1, int(round(base * YAJU_BEAST_DAMAGE_MULT)))
    if enemy_curry_fist_timer > 0:
        return int(round(base * 1.5))
    if enemy_char == "long_coat":
        return max(1, int(round(base * KMR_DAMAGE_MULT)))
    if enemy_char == "white_tshirt":
        return max(1, int(round(base * 1.2)))
    if enemy_char == "black_jacket":
        return max(1, int(round(base * 1.6)))
    if enemy_char == "katana":
        return max(1, int(round(base * (1.3 if enemy_katsuragi_barehand else 1.05))))
    if enemy_char == "spear" and kind in KBTIT_DAMAGE:
        _tbl = KBTIT_BAREHAND_DAMAGE if enemy_kbtit_barehand else KBTIT_DAMAGE
        return _tbl[kind] if base > 5 else max(1, _tbl[kind] // 6)
    if enemy_char == "gym":
        return max(1, int(round(base * (1.9 if enemy_hideshi_rage else 0.42))))
    return base

def spawn_clash_effect(cx, cy):
    # 飛び道具相殺: 閃光＋オレンジ/黄色の火花・破片を飛び散らせる
    import math
    clash_flashes.append([cx, cy, 12])
    for _ in range(28):
        ang = random.uniform(0, 360)
        spd = random.uniform(1.2, 6.5)
        life = random.randint(18, 30)
        color = random.choice(((255,120,0),(255,175,25),(255,220,90),(255,80,0),(255,255,220)))
        clash_particles.append([cx, cy, math.cos(math.radians(ang)) * spd,
                                math.sin(math.radians(ang)) * spd - 1.5,
                                life, life, random.randint(3, 6), color])

def try_parry():
    # パリイ成功: ダメージ無効＋敵を大きく怯ませて反撃チャンス
    global shankh_parry_timer, parry_success_timer, enemy_stun, enemy_vx, super_gauge, hitstop, skill_text, skill_text_timer
    if player_char != "blue_glasses" or shankh_parry_timer <= 0:
        return False
    shankh_parry_timer = 0
    parry_success_timer = 24
    if not (enemy_char == "black_jacket" and enemy_komai_armor_timer > 0):
        # アーマー付与中のKOMAIはパリイでもひるまない（ダメージ無効だけ成立）
        enemy_stun = 55
        enemy_vx = 5 * facing
    super_gauge = min(100, super_gauge + 25 * GAUGE_GAIN_MULT["blue_glasses"])  # Shankhはゲージ増加0.9倍
    hitstop = 6
    skill_text = "PARRY!"
    skill_text_timer = 60
    print("パリイ成功！")
    return True

def draw_indian_flag(cx, cy, angle, scale=1.0, direction=None):
    d = facing if direction is None else direction
    img = shankh_skill_effects.get("flag_attack_effect")
    if img is not None:
        w = max(1, int(190 * scale)); h = max(1, int(152 * scale))
        img = pygame.transform.smoothscale(img, (w, h))
        if d == -1:
            img = pygame.transform.flip(img, True, False)
        img = pygame.transform.rotate(img, angle * d)
        screen.blit(img, img.get_rect(center=(cx, cy)).topleft)
        return
    # 画像が無い場合の簡易インド国旗
    import math
    pole_top = (cx - 70 * d, cy - 70)
    pole_bot = (cx - 85 * d, cy + 80)
    pygame.draw.line(screen, (110, 70, 35), pole_bot, pole_top, 7)
    for i, col in enumerate(((255,153,51),(255,255,255),(19,136,8))):
        y = cy - 68 + i * 30
        pts = [(cx - 68*d, y), (cx + 75*d, y + 8), (cx + 75*d, y + 36), (cx - 68*d, y + 30)]
        pygame.draw.polygon(screen, col, pts)
    pygame.draw.circle(screen, (0,0,128), (int(cx), int(cy - 28)), 13, 3)

time_left = 99
frame_count = 0
player_wins = 0
enemy_wins = 0
round_counted = False
difficulty = "NORMAL"
# CPUの攻撃間隔(interval)はフィードバックを受けて全体に少し長くした。
# INSANE/BEASTは従来の鬼畜さを残すため最小限の調整にとどめる。
params = {
    "EASY" : {"speed":3,"interval":75,"guard":20},
    "NORMAL" : {"speed":4,"interval":52,"guard":40},
    "HARD" : {"speed":5,"interval":38,"guard":60},
    "ONI" : {"speed":6,"interval":28,"guard":80},
    "INSANE" : {"speed":10,"interval":14,"guard":98},
    "BEAST" : {"speed":81,"interval":10,"guard":99.999999}
}
enemy_guard_timer = 0
enemy_crouch_timer = 0
enemy_retreat_timer = 0
enemy_vx = 0
player_vx = 0
hitstop = 0
shake = 0
enemy_stun = 0
player_stun = 0
player_down_timer = 0  # GTドロップキック等で転倒中（koポーズ・行動不可）
enemy_down_timer = 0
# 無敵時間: 被弾直後の短い無敵（追撃・はめ防止）と、転倒からの起き上がり無敵。
# 多段技（カレーの雨/コマファイアー/拳連打/つかみ攻撃/GAKI超必殺）は被弾直後無敵の対象外で、
# 技の本来の多段ヒットはそのまま入る。起き上がり無敵は多段技も止める（GAKI確定勝利だけ例外）。
POST_HIT_INVULN_FRAMES = 10
WAKEUP_INVULN_FRAMES = 36
player_invuln_timer = 0
enemy_invuln_timer = 0
player_wakeup_invuln = False
enemy_wakeup_invuln = False
_frame_start_player_stun = 0
_frame_start_enemy_stun = 0
_frame_start_player_hit_heavy = False
_frame_start_enemy_hit_heavy = False
attack_timer = 0
dash_timer = 0
dash_direction = 1
player_step_window = 0  # ステップ中〜直後だけ踏み込み技が出せる
tap_timer = 0
tap_direction = 0
prev_a = False
prev_d = False
guard_frames = 0
prev_guarding = False
enemy_dash_timer = 0
enemy_dash_direction = 1
enemy_step_window = 0
player_attack_kind = ""
player_attack_total = 1
curry_pose_timer = 0
enemy_curry_pose_timer = 0
player_guard_hit_timer = 0
enemy_hit_heavy = False
player_hit_heavy = False
running =True
player_x = 100
player_y = 300
velocity_y = 0
on_ground = True
enemy_x = 650
enemy_hp = 240
punch_pressed = False
kick_pressed = False
jump_kick_used = False
dive_kick_active = False
dive_kick_hit_done = False
dive_direction = 1
enemy_dive_active = False
enemy_dive_hit_done = False
enemy_dive_direction = -1
game_over = False
player_hp = 240
enemy_timer = 1
enemy_attack = 1
curry_active = False
curry_owner_char = "blue_glasses"  # 飛び道具の見た目（葛城は斬撃波）
curry_x = 0
curry_y = 0
curry_pressed = False
curry_direction = 1
enemy_curry_active = False
enemy_curry_owner_char = "blue_glasses"
enemy_curry_x = 0
enemy_curry_y = 0
enemy_curry_direction = - 1
curry_cooldown = 0
enemy_y = 300
enemy_velocity_y = 0
enemy_on_ground = True
training = False
two_player = False          # TrueならP2を人間が操作する（敵AIは動かない）
move_list_mode = False      # キャラ技説明画面
move_list_select = 4        # 技説明で表示中のキャラ（最初はShankh）
move_list_return = "mode"   # "mode" / "training" / "pause" / "select"
move_list_scroll = 0
MOUSE_BACK_RECT = pygame.Rect(8, 6, 100, 34)  # メニュー左上の「戻る」ボタン（マウス用）
prev_f2 = False
# 操作キー（2026-12-30変更: AI戦・トレーニングは前のまま、新配置は2P VSだけ）
# AI戦・トレーニング P1: A左 Sガード Wジャンプ D右 Xしゃがみ / Jパンチ Kキック L飛び道具
#     U/I/O必殺 / SPACE超必殺 / Mコマファイアー（追加技） / Shift+パンチ・キック=強攻撃
# 2P VS P1: A左 Sガード Wジャンプ D右 Xしゃがみ / Fパンチ Gキック H飛び道具 / R=U必殺 T=I必殺 Y=O必殺
#     SPACE超必殺 / Bコマファイアー（追加技） / 左Shift+パンチ・キック=強攻撃
# 2P VS P2: J左 Kガード Iジャンプ L右 ¥しゃがみ / ;パンチ :キック ]飛び道具 / O=U必殺 P=I必殺 @=O必殺
#     Enter超必殺（SPACEはP1と競合するため） / /コマファイアー（追加技） / 右Shift+パンチ・キック=強攻撃
# 内部ではP1の攻撃ボタンを旧配置の論理キー J/K/L/U/I/O/M/SPACE に正規化し、
# 2P VSの時だけ F/G/H/R/T/Y/B をその論理キーへ変換する（AI戦で新キーは効かない）。
# （日本語キーボードの ; : ] @ ¥ / も拾えるよう、キーコードと入力文字の両方で判定する）
P2_KEY_PUNCH = getattr(pygame, "K_SEMICOLON", 59)      # ;
P2_KEY_KICK = getattr(pygame, "K_COLON", 58)           # :
P2_KEY_PROJECTILE = getattr(pygame, "K_RIGHTBRACKET", 93)  # ]
P2_KEY_SPECIAL_O = getattr(pygame, "K_AT", 64)         # @（O必殺に対応）
P2_KEY_CROUCH = getattr(pygame, "K_YEN", 165)          # ¥（日本語キーボード）
P2_SYMBOL_KEYS = {P2_KEY_PUNCH: ";", P2_KEY_KICK: ":", P2_KEY_PROJECTILE: "]",
                  P2_KEY_SPECIAL_O: "@", P2_KEY_CROUCH: "¥", pygame.K_BACKSLASH: "¥",
                  pygame.K_SLASH: "/"}
P2_SYMBOL_TO_KEY = {";": P2_KEY_PUNCH, ":": P2_KEY_KICK, "]": P2_KEY_PROJECTILE,
                    "@": P2_KEY_SPECIAL_O, "¥": P2_KEY_CROUCH, "/": pygame.K_SLASH}
p2_symbol_held = set()      # ; : ] @ ¥ / の押下状態（文字で保持）
p2_left_held = False
p2_right_held = False
p2_guard_held = False
p2_jump_held = False
p2_crouch_held = False
p2_prev_keys = set()
p2_pressed = set()
p2_guarding = False
p2_crouching = False
p2_guard_frames = 0
p2_prev_guarding = False
p2_just_guard = False
p2_attack_timer = 0
p2_attack_total = 1
p2_attack_kind = ""
p2_punch_pressed = False    # P2通常技の入力保持（硬直中に押しても硬直明けに出る。P1と同じ）
p2_kick_pressed = False
p2_pending_kind = ""
p2_pending_timer = 0
p2_jump_used = False
p2_tap_timer = 0
p2_tap_direction = 0
p2_prev_left = False
p2_prev_right = False
p2_curry_pressed = False
p2_curry_cooldown = 0
p2_super_buffer = 0
enemy_parry_timer = 0       # P2 Shankhのパリイ
enemy_parry_cooldown = 0
enemy_gaki_threat_button = ""
enemy_gaki_threat_deadline = -1
enemy_gaki_threat_damage = 0
enemy_gaki_threat_attempted = False
prev_move_list_key = False
fullscreen = False
combo_count = 0
combo_damage = 0
combo_timer = 0
combo_active = False        # P1コンボ継続中（相手がのけぞり中）。補正・追撃判定に使う
p2_combo_count = 0
p2_combo_damage = 0
p2_combo_timer = 0
p2_combo_active = False     # P2（2P VS人間）コンボ継続中
# SF風コンボ状態: history=ターゲット進行 / window=ターゲット受付 / cancel_window=必殺キャンセル受付
# connection=直近のつなぎ方(TARGET/LINK/CANCEL)
def _new_combo_route_state():
    return {"history": [], "window": 0, "cancel_window": 0, "last_kind": "",
            "connection": "", "flash": 0, "flash_text": "", "advantage": 0, "blocked": False}
p1_route = _new_combo_route_state()
p2_route = _new_combo_route_state()
p1_buffered_kind = ""       # 目押し用入力バッファ（硬直中に押した通常技を硬直明けに出す）
p1_buffer_timer = 0
p2_buffered_kind = ""
p2_buffer_timer = 0
damage_popups = []
# Shankh固有スキル状態
shankh_parry_timer = 0
parry_cooldown = 0
parry_success_timer = 0
flag_timer = 0
flag_hit_done = False
flag_cooldown = 0
curry_fist_timer = 0
super_gauge = 0
enemy_super_gauge = 0
super_timer = 0
super_hits = 0
curry_rain = []
skill_text = ""
skill_text_timer = 0
# 敵Shankh固有スキル状態（プレイヤー側と対になる）
enemy_flag_timer = 0
enemy_flag_hit_done = False
enemy_flag_cooldown = 0
enemy_curry_fist_timer = 0
enemy_super_timer = 0
enemy_super_hits = 0
enemy_curry_rain = []
enemy_skill_cooldown = 0
# MUR固有スキル状態（論理キーU/I/O、超必殺SPACE、飛び道具L便乗バースト。2P VSではP1 R/T/Y・H、P2 O/P/@・]）
water_balls = []          # [x, y, direction, delay] 便乗バーストの水玉（2連撃）
enemy_water_balls = []
mur_grab_state = ""       # "player"=P1がつかんでいる / "enemy"=P2がつかんでいる
mur_grab_dir = 1
mur_grab_timer = 0
mur_grab_escape = 0.0
mur_grab_startup = 0
mur_grab_cooldown = 0
mur_pummel_timer = 0
enemy_mur_grab_startup = 0
enemy_mur_grab_cooldown = 0
enemy_mur_pummel_timer = 0
mur_sword_thrust_timer = 0  # 一振りのモーション残り（持続状態なし）
mur_sword_hit_done = True
mur_barrier_timer = 0     # 飛び道具無効バリア残り時間（4秒）
enemy_mur_sword_thrust_timer = 0
enemy_mur_sword_hit_done = True
enemy_mur_barrier_timer = 0
mur_super_ball = None     # [x, y, direction, is_enemy, hit_done] 超必殺の巨大弾
mur_pending_attack_kind = ""  # MUR通常技の発生待ち（発生を遅らせてはめ防止）
mur_pending_attack_timer = 0
def clear_mur_state():
    global water_balls, enemy_water_balls, mur_grab_state, mur_grab_timer, mur_grab_escape
    global mur_grab_startup, mur_grab_cooldown, mur_pummel_timer
    global enemy_mur_grab_startup, enemy_mur_grab_cooldown, enemy_mur_pummel_timer
    global mur_sword_thrust_timer, mur_sword_hit_done, mur_barrier_timer
    global enemy_mur_sword_thrust_timer, enemy_mur_sword_hit_done
    global enemy_mur_barrier_timer, mur_super_ball, mur_pending_attack_kind, mur_pending_attack_timer
    water_balls = []; enemy_water_balls = []
    mur_grab_state = ""; mur_grab_timer = 0; mur_grab_escape = 0.0
    mur_grab_startup = 0; mur_grab_cooldown = 0; mur_pummel_timer = 0
    enemy_mur_grab_startup = 0; enemy_mur_grab_cooldown = 0; enemy_mur_pummel_timer = 0
    mur_sword_thrust_timer = 0; mur_sword_hit_done = True; mur_barrier_timer = 0
    enemy_mur_sword_thrust_timer = 0; enemy_mur_sword_hit_done = True
    enemy_mur_barrier_timer = 0; mur_super_ball = None
    mur_pending_attack_kind = ""; mur_pending_attack_timer = 0
# KOMAI固有スキル状態（論理キーL長押しチャージ、Uカウンター Iコーラ Oアーマー Mコマファイアー、超必殺SPACE）
komai_fatigue = 0.0           # 疲労ゲージ 0-100。MAXで息切れスタン3秒
enemy_komai_fatigue = 0.0
komai_breathless_timer = 0
enemy_komai_breathless_timer = 0
komai_charge_frames = 0       # 飛び道具キー長押し中フレーム数（0=チャージしていない）
komai_charge_release_timer = 0
komai_charge_hit_done = True
komai_charge_damage = 0
komai_counter_timer = 0
komai_counter_cooldown = 0
komai_cola_timer = 0          # コーラを飲んでいる最中
komai_speed_timer = 0         # コーラ後の攻撃速度アップ残り（3秒）
komai_armor_timer = 0         # スーパーアーマー付与の残り
komai_tackle_timer = 0        # ショルダータックル中
komai_tackle_dir = 1
komai_tackle_distance = 0.0
komai_tackle_hit_done = True
komai_fire_timer = 0          # コマファイアー（口から火炎放射）
enemy_komai_charge_frames = 0
enemy_komai_charge_target = 60
enemy_komai_charge_release_timer = 0
enemy_komai_charge_hit_done = True
enemy_komai_charge_damage = 0
enemy_komai_counter_timer = 0
enemy_komai_counter_cooldown = 0
enemy_komai_cola_timer = 0
enemy_komai_speed_timer = 0
enemy_komai_armor_timer = 0
enemy_komai_tackle_timer = 0
enemy_komai_tackle_dir = -1
enemy_komai_tackle_distance = 0.0
enemy_komai_tackle_hit_done = True
enemy_komai_fire_timer = 0
# GT固有スキル状態（論理キーUドリル1/5 Iドラム1/4 Oドロップキック1/4 超必殺SPACE影分身）
# 攻撃速度が糞速い代わり通常技で相手が怯まない。HPは少なめ(190)
gt_drill_timer = 0
gt_drill_dir = 1
gt_drill_hit_done = True
gt_drum_timer = 0
gt_dropkick_timer = 0
gt_dropkick_dir = 1
gt_dropkick_hit_done = True
gt_clone_charges = 0       # 影分身の残り回数（攻撃を無効化して煙と共に別の場所へ）
gt_clone_pose_timer = 0
enemy_gt_drill_timer = 0
enemy_gt_drill_dir = -1
enemy_gt_drill_hit_done = True
enemy_gt_drum_timer = 0
enemy_gt_dropkick_timer = 0
enemy_gt_dropkick_dir = -1
enemy_gt_dropkick_hit_done = True
enemy_gt_clone_charges = 0
enemy_gt_clone_pose_timer = 0
gt_smoke = []              # [x, y, 残りフレーム, 最大フレーム] 影分身の煙
def spawn_gt_smoke(cx, cy):
    gt_smoke.append([cx, cy, 34, 34])
def clear_gt_state():
    global gt_drill_timer, gt_drill_hit_done, gt_drum_timer, gt_dropkick_timer, gt_dropkick_hit_done
    global gt_clone_charges, gt_clone_pose_timer
    global enemy_gt_drill_timer, enemy_gt_drill_hit_done, enemy_gt_drum_timer
    global enemy_gt_dropkick_timer, enemy_gt_dropkick_hit_done
    global enemy_gt_clone_charges, enemy_gt_clone_pose_timer, gt_smoke
    gt_drill_timer = 0; gt_drill_hit_done = True; gt_drum_timer = 0
    gt_dropkick_timer = 0; gt_dropkick_hit_done = True
    gt_clone_charges = 0; gt_clone_pose_timer = 0
    enemy_gt_drill_timer = 0; enemy_gt_drill_hit_done = True; enemy_gt_drum_timer = 0
    enemy_gt_dropkick_timer = 0; enemy_gt_dropkick_hit_done = True
    enemy_gt_clone_charges = 0; enemy_gt_clone_pose_timer = 0
    gt_smoke = []
# KMR固有スキル状態（論理キーU稲妻1/5 Iカウンター1/4 超必殺SPACE、飛び道具Lカレー）
# 攻撃力高め（1.35倍）・発生は普通・HP多め（280）
# 超必殺はゲージが一部（1/5以上）でも出せて、溜めた割合だけ連打が長くなる
kmr_lightning_timer = 0    # 38→15が溜め（黒雲）、14で落雷、13→0が稲妻の残像
kmr_lightning_x = 0        # 落雷地点（相手の中心を追うのでジャンプ/しゃがみではよけられない）
enemy_kmr_lightning_timer = 0
enemy_kmr_lightning_x = 0
kmr_barrage_timer = 0      # 拳連打の残りフレーム（近距離必中）
kmr_barrage_hits = 0
kmr_barrage_max_hits = 12  # ゲージの割合で決まる連打回数（MAXで12発）
kmr_barrage_dir = 1
kmr_counter_timer = 0      # カウンター構えの残り（受けた技の1.5倍で返す）
kmr_super_buffer = 0       # SPACE入力バッファ（硬直中などに押しても捨てず、動けるようになったら発動）
enemy_kmr_barrage_timer = 0
enemy_kmr_barrage_hits = 0
enemy_kmr_barrage_max_hits = 12
enemy_kmr_barrage_dir = -1
enemy_kmr_counter_timer = 0
def clear_kmr_state():
    global kmr_lightning_timer, enemy_kmr_lightning_timer
    global kmr_barrage_timer, kmr_barrage_hits, kmr_barrage_max_hits, kmr_counter_timer, kmr_super_buffer
    global enemy_kmr_barrage_timer, enemy_kmr_barrage_hits, enemy_kmr_barrage_max_hits, enemy_kmr_counter_timer
    kmr_lightning_timer = 0; enemy_kmr_lightning_timer = 0
    kmr_barrage_timer = 0; kmr_barrage_hits = 0; kmr_barrage_max_hits = 12; kmr_counter_timer = 0; kmr_super_buffer = 0
    enemy_kmr_barrage_timer = 0; enemy_kmr_barrage_hits = 0; enemy_kmr_barrage_max_hits = 12; enemy_kmr_counter_timer = 0
# YAJU固有スキル状態（基本スペックはShankhと同じ。通常必殺なし、超必殺が2つ）
# U:ビースト（野獣化。HPが6割になる代わり攻撃力2倍。一度なったら戻れない。変身時に爆発）
# I:アイスティー（相手を5秒眠らせて操作不能にする） どちらもゲージMAXで発動
yaju_beast = False
enemy_yaju_beast = False
yaju_transform_timer = 0
enemy_yaju_transform_timer = 0
yaju_ice_tea_timer = 0
enemy_yaju_ice_tea_timer = 0
player_sleep_timer = 0
enemy_sleep_timer = 0
yaju_explosions = []       # [x, y, 残りフレーム] ビースト化の爆発演出
def clear_yaju_state():
    global yaju_beast, enemy_yaju_beast, yaju_transform_timer, enemy_yaju_transform_timer
    global yaju_ice_tea_timer, enemy_yaju_ice_tea_timer, player_sleep_timer, enemy_sleep_timer
    global yaju_explosions
    yaju_beast = False; enemy_yaju_beast = False
    yaju_transform_timer = 0; enemy_yaju_transform_timer = 0
    yaju_ice_tea_timer = 0; enemy_yaju_ice_tea_timer = 0
    player_sleep_timer = 0; enemy_sleep_timer = 0
    yaju_explosions = []
def clear_yaju_round_state():
    # ラウンド間: ビースト化は戻れないので維持する。眠りと演出だけ消す
    global yaju_transform_timer, enemy_yaju_transform_timer
    global yaju_ice_tea_timer, enemy_yaju_ice_tea_timer, player_sleep_timer, enemy_sleep_timer
    global yaju_explosions
    yaju_transform_timer = 0; enemy_yaju_transform_timer = 0
    yaju_ice_tea_timer = 0; enemy_yaju_ice_tea_timer = 0
    player_sleep_timer = 0; enemy_sleep_timer = 0
    yaju_explosions = []
# GAKInoShankh固有状態（ネタキャラ: 攻撃力0・HP100）
# 相手の攻撃が始まってから8フレーム以内に同じボタンを押すと捌き成功:
# その攻撃のダメージ0＋相手の背後へ回る。成功ごとに捌きゲージが溜まり、
# 10回成功で自動超必殺「ロケットランチャー＆マシンガン」（確定勝利）。
# 自分のカレーバーストで相手の飛び道具を相殺しても捌き成功になる。
GAKI_MAX_HP = 100
GAKI_MIRROR_WINDOW = 8       # 捌き受付（フレーム）
GAKI_SABAKI_MAX = 10         # 捌き成功10回で自動超必殺
gaki_frame = 0
gaki_threat_button = ""      # P1 GAKIへの攻撃のボタン（"J"/"K"/"L"/"U"/"I"/"O"/"M"/"SPACE"）
gaki_threat_deadline = -1
gaki_threat_damage = 0       # 捌く前に食らった分（成功時に戻す）
gaki_threat_attempted = False
gaki_last_press = {}         # ボタン -> 押したフレーム
player_mirror_timer = 0      # 捌き成功後の無効化残り
enemy_mirror_timer = 0
player_mirror_pose_timer = 0
enemy_mirror_pose_timer = 0
player_sabaki_count = 0      # 捌きゲージ（0-10、ラウンドごとにリセット）
enemy_sabaki_count = 0
enemy_mirror_cooldown = 0
gaki_super_timer = 0
gaki_super_owner = ""
gaki_rockets = []            # [x, y, vx, vy, owner]
gaki_bullets = []            # [x, y, vx, vy, owner]
gaki_snapshot = {}
def clear_gaki_state():
    global gaki_threat_button, gaki_threat_deadline, gaki_threat_damage, gaki_threat_attempted
    global player_mirror_timer, enemy_mirror_timer, player_mirror_pose_timer, enemy_mirror_pose_timer
    global player_sabaki_count, enemy_sabaki_count, enemy_mirror_cooldown
    global gaki_super_timer, gaki_super_owner, gaki_rockets, gaki_bullets, gaki_last_press
    gaki_threat_button = ""; gaki_threat_deadline = -1; gaki_threat_damage = 0; gaki_threat_attempted = False
    player_mirror_timer = 0; enemy_mirror_timer = 0
    player_mirror_pose_timer = 0; enemy_mirror_pose_timer = 0
    player_sabaki_count = 0; enemy_sabaki_count = 0; enemy_mirror_cooldown = 0
    gaki_super_timer = 0; gaki_super_owner = ""; gaki_rockets = []; gaki_bullets = []
    gaki_last_press = {}
def clear_gaki_round_state():
    # ラウンド間: 捌きゲージは0にリセット。脅威・無効化・超必殺も消す
    global gaki_threat_button, gaki_threat_deadline, gaki_threat_damage, gaki_threat_attempted
    global player_mirror_timer, enemy_mirror_timer, player_mirror_pose_timer, enemy_mirror_pose_timer
    global player_sabaki_count, enemy_sabaki_count
    global enemy_mirror_cooldown, gaki_super_timer, gaki_super_owner, gaki_rockets, gaki_bullets
    gaki_threat_button = ""; gaki_threat_deadline = -1; gaki_threat_damage = 0; gaki_threat_attempted = False
    player_mirror_timer = 0; enemy_mirror_timer = 0
    player_mirror_pose_timer = 0; enemy_mirror_pose_timer = 0
    player_sabaki_count = 0; enemy_sabaki_count = 0
    enemy_mirror_cooldown = 0
    gaki_super_timer = 0; gaki_super_owner = ""; gaki_rockets = []; gaki_bullets = []
def gaki_move_behind(owner):
    # 捌き成功: 相手の背後へ回る（壁際で入らなければ反対側へ回り込む）
    global player_x, player_y, velocity_y, on_ground, player_vx, dash_timer
    global enemy_x, enemy_y, enemy_velocity_y, enemy_on_ground, enemy_vx, enemy_dash_timer
    if owner == "player":
        spawn_gt_smoke(player_x + 25, player_y + 35)
        behind = 1 if enemy_x >= player_x else -1
        new_x = max(0, min(750, enemy_x + behind * 95))
        if abs(new_x - enemy_x) < 70:
            new_x = max(0, min(750, enemy_x - behind * 95))
        player_x = new_x; player_y = 300; velocity_y = 0; on_ground = True
        player_vx = 0; dash_timer = 0
        spawn_gt_smoke(player_x + 25, player_y + 35)
    else:
        spawn_gt_smoke(enemy_x + 25, enemy_y + 35)
        behind = 1 if player_x >= enemy_x else -1
        new_x = max(0, min(750, player_x + behind * 95))
        if abs(new_x - player_x) < 70:
            new_x = max(0, min(750, player_x - behind * 95))
        enemy_x = new_x; enemy_y = 300; enemy_velocity_y = 0; enemy_on_ground = True
        enemy_vx = 0; enemy_dash_timer = 0
        spawn_gt_smoke(enemy_x + 25, enemy_y + 35)
def gaki_register_success(owner, reason="捌き成功"):
    # 捌き成功: ゲージ+1、背後へ回る。10回で自動超必殺（確定勝利）
    global player_sabaki_count, enemy_sabaki_count
    global player_mirror_pose_timer, enemy_mirror_pose_timer
    global cutin_timer, cutin_owner, cutin_kind, skill_text, skill_text_timer
    global combo_count, combo_damage, combo_timer, combo_active
    global p2_combo_count, p2_combo_damage, p2_combo_timer, p2_combo_active
    if game_over or gaki_super_timer > 0 or cutin_kind == "gaki_super":
        return
    if owner == "player":
        player_sabaki_count = min(GAKI_SABAKI_MAX, player_sabaki_count + 1)
        player_mirror_pose_timer = 22
        count = player_sabaki_count
    else:
        enemy_sabaki_count = min(GAKI_SABAKI_MAX, enemy_sabaki_count + 1)
        enemy_mirror_pose_timer = 22
        count = enemy_sabaki_count
    gaki_move_behind(owner)
    # GAKIのコンボは攻撃ではなく捌きの連続成功として数える
    if owner == "player":
        combo_count = count; combo_damage = 0; combo_active = True; combo_timer = COMBO_DISPLAY_LINGER_FRAMES
    else:
        p2_combo_count = count; p2_combo_damage = 0; p2_combo_active = True; p2_combo_timer = COMBO_DISPLAY_LINGER_FRAMES
    skill_text = f"{reason}！ 捌き{count}/{GAKI_SABAKI_MAX}"
    skill_text_timer = 65
    print(("P1 " if owner == "player" else "P2 ") + reason + f"！ ダメージ0・背後へ 捌きゲージ {count}/{GAKI_SABAKI_MAX}")
    if count >= GAKI_SABAKI_MAX:
        if owner == "player":
            player_sabaki_count = 0
        else:
            enemy_sabaki_count = 0
        cutin_timer = CUTIN_FRAMES
        cutin_owner = owner
        cutin_kind = "gaki_super"
        skill_text = ""
        skill_text_timer = 0
        print(("P1 " if owner == "player" else "P2 ") + "捌き10回！ 自動超必殺 ロケットランチャー＆マシンガン！")
# 葛城固有状態（刀1本で戦う。ガードで飛び道具を跳ね返す）
# U:見切り(1/5) 相手の攻撃を見切って1秒スタン / I:素手(1/3) 刀を地面に突き刺して素手で戦う
#   素手は攻撃・移動が速い代わり射程が短く、跳ね返しと斬撃波は使えない。
#   刀の近くでもう一度Iを押すと無料で刀を拾える / SPACE:超必殺「動くと当たらないだろ！？」
#   SPACE長押しでチャージ→離すと前方へダッシュして壁まで行き、反対の壁から戻ってくる（2回当たる）
katsuragi_barehand = False
katsuragi_sword_x = None        # 突き刺した刀のx座標（素手中だけ）
katsuragi_mikiri_timer = 0
katsuragi_plant_timer = 0       # 刀を刺す/拾うモーション残り
katsuragi_plant_pending = ""    # "plant" / "pickup"（モーション完了で切り替わる）
katsuragi_super_state = ""      # "" / "charge" / "dash1" / "wait" / "dash2"
katsuragi_super_charge = 0
katsuragi_super_timer = 0
katsuragi_super_dir = 1
katsuragi_super_hit_done = True
enemy_katsuragi_barehand = False
enemy_katsuragi_sword_x = None
enemy_katsuragi_mikiri_timer = 0
enemy_katsuragi_plant_timer = 0
enemy_katsuragi_plant_pending = ""
enemy_katsuragi_super_state = ""
enemy_katsuragi_super_charge = 0
enemy_katsuragi_super_timer = 0
enemy_katsuragi_super_dir = -1
enemy_katsuragi_super_hit_done = True
def clear_katsuragi_state():
    global katsuragi_barehand, katsuragi_sword_x, katsuragi_mikiri_timer
    global katsuragi_plant_timer, katsuragi_plant_pending
    global katsuragi_super_state, katsuragi_super_charge, katsuragi_super_timer
    global katsuragi_super_hit_done
    global enemy_katsuragi_barehand, enemy_katsuragi_sword_x, enemy_katsuragi_mikiri_timer
    global enemy_katsuragi_plant_timer, enemy_katsuragi_plant_pending
    global enemy_katsuragi_super_state, enemy_katsuragi_super_charge
    global enemy_katsuragi_super_timer, enemy_katsuragi_super_hit_done
    katsuragi_barehand = False; katsuragi_sword_x = None; katsuragi_mikiri_timer = 0
    katsuragi_plant_timer = 0; katsuragi_plant_pending = ""
    katsuragi_super_state = ""; katsuragi_super_charge = 0; katsuragi_super_timer = 0
    katsuragi_super_hit_done = True
    enemy_katsuragi_barehand = False; enemy_katsuragi_sword_x = None
    enemy_katsuragi_mikiri_timer = 0
    enemy_katsuragi_plant_timer = 0; enemy_katsuragi_plant_pending = ""
    enemy_katsuragi_super_state = ""; enemy_katsuragi_super_charge = 0
    enemy_katsuragi_super_timer = 0; enemy_katsuragi_super_hit_done = True
# kbtit固有状態（槍。射程長め・攻撃頻度低め）
# U:槍投げ(1/3) ガード貫通・ジャンプ/しゃがみ回避可・当たっても外れても槍が刺さり、命中で相手の攻撃速度低下
# I:槍大回転(1/2) その場で回す持続多段 / SPACE:超必殺「おじさんだと盾に」女神化して格子状に神聖な槍を降らす
kbtit_spear = None        # [x, y, dir, state("fly"/"stuck"), timer] 刺さった槍は拾うまで残る
kbtit_barehand = False    # 槍投げ後・Oで槍を刺した後は素手（速いが射程短い。槍技・超必殺不可）
kbtit_plant_timer = 0
kbtit_plant_pending = ""  # "plant" / "pickup"
kbtit_spin_timer = 0
kbtit_super_timer = 0
kbtit_super_hits = 0
kbtit_super_spears = []  # [x, y, vy, owner, tracking, hit_done] 格子状に降る金槍（実体・当たり判定あり）
player_slow_timer = 0     # 槍投げ命中で攻撃速度低下中（P1側が受けた）
enemy_kbtit_spear = None
enemy_kbtit_barehand = False
enemy_kbtit_plant_timer = 0
enemy_kbtit_plant_pending = ""
enemy_kbtit_spin_timer = 0
enemy_kbtit_super_timer = 0
enemy_kbtit_super_hits = 0
enemy_slow_timer = 0
def clear_kbtit_state():
    global kbtit_spear, kbtit_barehand, kbtit_plant_timer, kbtit_plant_pending
    global kbtit_spin_timer, kbtit_super_timer, kbtit_super_hits, kbtit_super_spears, player_slow_timer
    global enemy_kbtit_spear, enemy_kbtit_barehand, enemy_kbtit_plant_timer, enemy_kbtit_plant_pending
    global enemy_kbtit_spin_timer, enemy_kbtit_super_timer, enemy_kbtit_super_hits, enemy_slow_timer
    global black_flash_timer, black_flash_x, black_flash_y
    kbtit_spear = None; kbtit_barehand = False; kbtit_plant_timer = 0; kbtit_plant_pending = ""
    kbtit_spin_timer = 0; kbtit_super_timer = 0; kbtit_super_hits = 0; kbtit_super_spears = []; player_slow_timer = 0
    enemy_kbtit_spear = None; enemy_kbtit_barehand = False
    enemy_kbtit_plant_timer = 0; enemy_kbtit_plant_pending = ""
    enemy_kbtit_spin_timer = 0; enemy_kbtit_super_timer = 0; enemy_kbtit_super_hits = 0; enemy_slow_timer = 0
    black_flash_timer = 0; black_flash_x = 0; black_flash_y = 0
# ひでし固有状態（白い体操服。HP半分以下で自動怒りモード「痛いんだよおおおお！」）
# 怒り前: 高耐久（被ダメージ0.65倍・HP320）低火力0.42倍 / U:やめちくりバスター(ゲージ70%・必中・中火力)
# 怒り後: 上裸体操服・腕4本に刀4本・高火力1.9倍・低耐久（被ダメージ1.35倍）。必殺技は消え、カレーバーストも出せない
hideshi_rage = False
hideshi_rage_timer = 0
hideshi_buster_timer = 0
enemy_hideshi_rage = False
enemy_hideshi_rage_timer = 0
enemy_hideshi_buster_timer = 0
def clear_hideshi_state():
    global hideshi_rage, hideshi_rage_timer, hideshi_buster_timer
    global enemy_hideshi_rage, enemy_hideshi_rage_timer, enemy_hideshi_buster_timer
    hideshi_rage = False; hideshi_rage_timer = 0; hideshi_buster_timer = 0
    enemy_hideshi_rage = False; enemy_hideshi_rage_timer = 0; enemy_hideshi_buster_timer = 0
frame_player_mikiri = False
frame_enemy_mikiri = False
# そのフレームに有効だった防御状態（被弾後処理で使う）
frame_player_counter = False
frame_enemy_counter = False
frame_player_armor = False
frame_enemy_armor = False
frame_player_charging = False
frame_enemy_charging = False
def clear_komai_state():
    global komai_fatigue, enemy_komai_fatigue, komai_breathless_timer, enemy_komai_breathless_timer
    global komai_charge_frames, komai_charge_release_timer, komai_charge_hit_done, komai_charge_damage
    global komai_counter_timer, komai_counter_cooldown, komai_cola_timer, komai_speed_timer, komai_armor_timer
    global komai_tackle_timer, komai_tackle_distance, komai_tackle_hit_done, komai_fire_timer
    global enemy_komai_charge_frames, enemy_komai_charge_release_timer, enemy_komai_charge_hit_done, enemy_komai_charge_damage
    global enemy_komai_counter_timer, enemy_komai_counter_cooldown, enemy_komai_cola_timer
    global enemy_komai_speed_timer, enemy_komai_armor_timer
    global enemy_komai_tackle_timer, enemy_komai_tackle_distance, enemy_komai_tackle_hit_done, enemy_komai_fire_timer
    komai_fatigue = 0.0; enemy_komai_fatigue = 0.0
    komai_breathless_timer = 0; enemy_komai_breathless_timer = 0
    komai_charge_frames = 0; komai_charge_release_timer = 0; komai_charge_hit_done = True; komai_charge_damage = 0
    komai_counter_timer = 0; komai_counter_cooldown = 0; komai_cola_timer = 0
    komai_speed_timer = 0; komai_armor_timer = 0
    komai_tackle_timer = 0; komai_tackle_distance = 0.0; komai_tackle_hit_done = True; komai_fire_timer = 0
    enemy_komai_charge_frames = 0; enemy_komai_charge_release_timer = 0
    enemy_komai_charge_hit_done = True; enemy_komai_charge_damage = 0
    enemy_komai_counter_timer = 0; enemy_komai_counter_cooldown = 0; enemy_komai_cola_timer = 0
    enemy_komai_speed_timer = 0; enemy_komai_armor_timer = 0
    enemy_komai_tackle_timer = 0; enemy_komai_tackle_distance = 0.0; enemy_komai_tackle_hit_done = True; enemy_komai_fire_timer = 0
def komai_projectile_null_active(enemy=False):
    # KOMAI: アーマー付与中・カウンター構え中・コマファイアー中は飛び道具を無効化
    if enemy:
        return enemy_char == "black_jacket" and (enemy_komai_armor_timer > 0 or enemy_komai_counter_timer > 0 or enemy_komai_fire_timer > 0)
    return player_char == "black_jacket" and (komai_armor_timer > 0 or komai_counter_timer > 0 or komai_fire_timer > 0)
# 超必殺カットイン / 飛び道具相殺エフェクト
cutin_timer = 0
cutin_owner = ""
cutin_kind = ""   # YAJUの超必殺の種類（"beast" / "ice_tea"）。他キャラは使わない
CUTIN_FRAMES = 42
PARRY_COST = 20       # パリイ: ゲージの1/5
FLAG_COST = 25        # フラッグアタック: ゲージの1/4
CURRY_FIST_COST = 25  # カレー拳強化: ゲージの1/4
MUR_COST = 100 / 3    # MURの通常必殺（つかみ/剣/バリア）: ゲージの1/3
# 攻撃を当てた時のゲージ増加倍率。MUR/YAJUは0.65倍、GTは0.85倍、Shankhは少し遅く0.9倍、他は等倍
GAUGE_GAIN_MULT = {"white_tshirt": 0.65, "blue_suit": 0.65, "beige_coat": 0.85, "blue_glasses": 0.9, "katana": 0.8, "spear": 0.9, "gym": 1.0}
KOMAI_COUNTER_COST = 25       # KOMAIカウンター: ゲージの1/4
KOMAI_ARMOR_COST = 25         # KOMAIスーパーアーマー付与: ゲージの1/4
KOMAI_COLA_COST = 100 / 3     # KOMAIコーラ: ゲージの1/3
KOMAI_FIRE_COST = 100 / 3     # KOMAIコマファイアー: ゲージの1/3
GT_DRILL_COST = 20            # GTドリル: ゲージの1/5
GT_DRUM_COST = 25             # GTドラム: ゲージの1/4
GT_DROPKICK_COST = 25         # GTドロップキック: ゲージの1/4
KMR_LIGHTNING_COST = 100 / 5  # KMR稲妻: ゲージの1/5
KMR_COUNTER_COST = 25         # KMRカウンター: ゲージの1/4（受けた技の1.5倍で返す）
KMR_SUPER_MIN_GAUGE = 20      # KMR超必殺はゲージ1/5から出せる（全消費、連打は割合で短くなる）
KMR_BARRAGE_MAX_HITS = 12     # ゲージMAX時の拳連打（12発×5=60ダメージ）
KMR_DAMAGE_MULT = 1.35        # KMR攻撃力（高め。発生は普通）
KMR_BARRAGE_RANGE = 175       # 超必殺「なめてんじゃねーぞ」が当たる距離（近距離必中）
YAJU_BEAST_DAMAGE_MULT = 2.0  # YAJUビースト化中の攻撃力（絶大）
YAJU_BEAST_HP_RATIO = 0.6     # ビースト化でHP（最大・現在とも）が6割になる
YAJU_BEAST_EXPLOSION_DAMAGE = 30  # ビースト化の瞬間の爆発（そこそこの威力）
YAJU_BEAST_EXPLOSION_CHIP = 8     # 爆発をガードした時のダメージ
YAJU_BEAST_EXPLOSION_RADIUS = 185 # 爆発が届く距離（中心同士）
YAJU_SLEEP_FRAMES = 300       # アイスティーの睡眠時間（5秒）
KATSURAGI_MIKIRI_COST = 100 / 5   # 葛城・見切り: ゲージの1/5
KATSURAGI_BAREHAND_COST = 100 / 3 # 葛城・素手: ゲージの1/3（刀を拾うのは無料）
KATSURAGI_MIKIRI_STUN = 60        # 見切り成功で相手が1秒スタン
KATSURAGI_MIKIRI_WINDOW = 22      # 見切りの受付（弱体化を戻して22F。空振り硬直も22F）
KATSURAGI_MIKIRI_RANGE = 300      # 見切りが反応する距離（弱体化を戻して300）
KATSURAGI_MIKIRI_PROJECTILE_RANGE = 180  # 見切りが飛び道具に反応する距離
KATSURAGI_PICKUP_RANGE = 85       # 刀を拾える距離（中心同士）
KBTIT_THROW_COST = 100 / 3       # kbtit槍投げ: ゲージの1/3
KBTIT_SPIN_COST = 50             # kbtit槍大回転: ゲージの1/2
KBTIT_HEAVY_STUN = 75            # kbtit強攻撃命中で相手が1.25秒スタン
KBTIT_SLOW_FRAMES = 300          # 槍投げ命中で相手の攻撃速度低下（5秒）
KBTIT_PICKUP_RANGE = 85          # 刺さった槍を拾える距離（中心同士）
KBTIT_BLACK_FLASH_RATE = 0.03    # 素手の通常技がクリーンヒットした時、黒閃が出る確率3%
black_flash_timer = 0            # 黒閃エフェクト残り
black_flash_x = 0
black_flash_y = 0
black_flash_owner = ""
frame_black_flash_on_player = False  # このフレームP1が黒閃を受けた（固定ダメージを耐久補正で減らさない）
frame_black_flash_on_enemy = False
def black_flash_damage(victim_max_hp):
    # 固定で相手の最大体力の75%を削る（HP240なら180。残りHPがそれ以下なら倒れる）
    return int(round(victim_max_hp * 0.75))
def roll_black_flash():
    # オンラインは対戦開始時に random.seed が同期されるため、同じフレーム・同じ順序で判定すれば両側一致する
    return random.random() < KBTIT_BLACK_FLASH_RATE
def trigger_black_flash(owner, victim_x, victim_y):
    global black_flash_timer, black_flash_x, black_flash_y, black_flash_owner, skill_text, skill_text_timer, hitstop, shake
    black_flash_timer = 36
    black_flash_owner = owner
    black_flash_x = victim_x + 25
    black_flash_y = victim_y + 35
    skill_text = "黒閃！！！" if owner == "player" else "P2 黒閃！！！"
    skill_text_timer = 90
    hitstop = max(hitstop, 12)
    shake = max(shake, 10)
    print(("P1" if owner == "player" else "P2") + " 黒閃！！！ 最大HPの75%固定ダメージ")
HIDESHI_BUSTER_COST = 70         # ひでし・やめちくりバスター: ゲージ70%消費
HIDESHI_MAX_HP = 320             # ひでしHP（怒り前は高耐久）
GT_GAUGE_FILL = 100 / (20 * 60)  # GTは必殺技ゲージが20秒で自動でMAXまで溜まる（攻撃を当てても0.85倍で増える）
GT_RECOVERY_MULT = 0.45       # GT通常技の硬直倍率（攻撃速度が糞速い）
KOMAI_ARMOR_FRAMES = 300      # アーマー付与の持続（5秒）。付与中は常時アーマーで全ての攻撃でひるまない
KOMAI_CHARGE_MAX = 90         # 飛び道具キー長押しチャージの上限フレーム
KOMAI_STARTUP = {             # KOMAI通常技の発生（遅い）。コーラ中は半分
    "light_punch": 8, "light_kick": 10, "crouch_punch": 8, "crouch_kick": 10,
    "forward_punch": 11, "forward_kick": 12, "back_punch": 12, "back_kick": 12,
    "heavy_punch": 16, "heavy_kick": 18,
    "air_punch": 8, "jump_kick": 10, "dive_kick": 10,
}
KOMAI_FATIGUE = {             # 技ごとの疲労の溜まり（以前の約半分。溜まりが早すぎたため）
    "light_punch": 3, "light_kick": 4, "crouch_punch": 3, "crouch_kick": 4,
    "forward_punch": 4.5, "forward_kick": 5, "back_punch": 5, "back_kick": 5,
    "heavy_punch": 7, "heavy_kick": 8,
    "air_punch": 3.5, "jump_kick": 4, "dive_kick": 4.5,
}
MUR_STUN_FRAMES = 72       # 腕剣スタン: 1.2秒（60fps）
MUR_RECOVERY_MULT = 0.85   # MUR通常技の硬直倍率（以前0.65。はめ防止に長め）
MUR_HITSTUN_BONUS = 2      # MUR通常技ののけぞり追加（以前+5）
MUR_SWORD_REACH = 185      # 腕剣の横リーチ（見た目の刃188と合わせる）
MUR_SWORD_HEIGHT = 130     # 腕剣の縦判定（以前145）
MUR_STARTUP = {            # MUR通常技の発生（フレーム）。以前は即発生
    "light_punch": 4, "light_kick": 5, "crouch_punch": 4, "crouch_kick": 5,
    "forward_punch": 6, "forward_kick": 7, "back_punch": 7, "back_kick": 7,
    "heavy_punch": 9, "heavy_kick": 10,
    "air_punch": 4, "jump_kick": 5, "dive_kick": 5,
}
# 通常技データ: ダメージ/ガード時/硬直(フレーム)/のけぞり/吹き飛び/ヒットストップ/リーチ/高さ/判定の高さ
# P1論理キー J=弱パンチ K=弱キック Shift+J/K=強 ステップ後 前+J/K=踏み込み 後+J=対空アッパー 後+K=足払い
# 空中 J=空中パンチ K=空中キック X+K=急降下キック（空中技は1ジャンプに1回。2P VS P1はF/G）
ATTACKS = {
    # startup=発生 / rec=ヒット後の残り硬直 / stun=のけぞり。stun-rec が目押しリンクの有利フレーム。
    # cancel=True の通常技だけ、ヒット/ガード直後に必殺技・飛び道具・超必殺で硬直をキャンセルできる。
    "light_punch":   {"name":"弱パンチ",     "dmg":10, "chip":2, "startup":4,  "rec":12, "stun":18, "kb":3, "stop":2, "reach":38, "y":18,  "h":24, "cancel":True},
    "heavy_punch":   {"name":"強パンチ",     "dmg":22, "chip":4, "startup":9,  "rec":30, "stun":25, "kb":7, "stop":5, "reach":42, "y":16,  "h":28, "cancel":True},
    "forward_punch": {"name":"踏み込み突き", "dmg":11, "chip":2, "startup":6,  "rec":16, "stun":21, "kb":5, "stop":3, "reach":55, "y":18,  "h":24, "step":20, "cancel":True},
    "back_punch":    {"name":"対空アッパー", "dmg":13, "chip":2, "startup":7,  "rec":24, "stun":18, "kb":4, "stop":4, "reach":38, "y":-38, "h":76, "launch":-9},
    "light_kick":    {"name":"弱キック",     "dmg":15, "chip":3, "startup":6,  "rec":16, "stun":23, "kb":4, "stop":3, "reach":52, "y":48,  "h":22, "cancel":True},
    "heavy_kick":    {"name":"強キック",     "dmg":28, "chip":5, "startup":11, "rec":36, "stun":27, "kb":9, "stop":6, "reach":58, "y":44,  "h":26},
    "forward_kick":  {"name":"踏み込み蹴り", "dmg":14, "chip":3, "startup":7,  "rec":19, "stun":21, "kb":6, "stop":4, "reach":62, "y":46,  "h":24, "step":24},
    "back_kick":     {"name":"足払い",       "dmg":12, "chip":2, "startup":7,  "rec":24, "stun":18, "kb":5, "stop":4, "reach":58, "y":62,  "h":20, "low":True, "launch":-5, "step":-10},
    "crouch_punch":  {"name":"しゃがみパンチ","dmg":8, "chip":2, "startup":4,  "rec":10, "stun":16, "kb":3, "stop":3, "reach":38, "y":50,  "h":20, "low":True, "cancel":True},
    "crouch_kick":   {"name":"しゃがみキック","dmg":15,"chip":3, "startup":7,  "rec":18, "stun":23, "kb":6, "stop":4, "reach":52, "y":60,  "h":20, "low":True, "cancel":True},
    "air_punch":     {"name":"空中パンチ",   "dmg":8,  "chip":2, "startup":4,  "rec":14, "stun":14, "kb":4, "stop":3, "reach":40, "y":16,  "h":26},
    "jump_kick":     {"name":"空中キック",   "dmg":13, "chip":3, "startup":6,  "rec":18, "stun":18, "kb":6, "stop":4, "reach":55, "y":44,  "h":26},
    "dive_kick":     {"name":"急降下キック", "dmg":14, "chip":3, "startup":5,  "rec":20, "stun":19, "kb":6, "stop":4, "reach":55, "y":48,  "h":30},
}
# --- SF風コンボ（Ver.1.4.0。数値調整はここだけ触ればよい） ---
# つなぎ方は3種類（ストリートファイター方式）:
#  1) 目押しリンク: 弱技はヒット時に有利（のけぞり>硬直）。硬直が終わってから次の技を出し、
#     発生が有利フレーム以内ならつながる。入力バッファ14Fで目押しを補助する。
#  2) 必殺キャンセル: cancel=True の通常技がヒット/ガードした直後だけ、硬直を中断して
#     飛び道具・必殺技・超必殺を出せる（通常技同士はキャンセルできない）。
#  3) ターゲットコンボ: キャラごとの決まった順番（分岐あり）だけ、硬直を中断して次を出せる。
# 空振りではどれも起きない。GTは怯ませない代わりターゲット/キャンセルでラッシュする。
COMBO_INPUT_BUFFER_FRAMES = 14
COMBO_TARGET_WINDOW_FRAMES = 18
COMBO_CANCEL_WINDOW_FRAMES = 16
# ダメージ補正: コンボ中の通常技の追撃だけに掛ける。2発目90%→3発目80%→…下限50%。
# 単発・飛び道具・必殺技・多段技のダメージは変えない。
COMBO_DAMAGE_SCALE_STEP = 0.10
COMBO_DAMAGE_SCALE_MIN = 0.50
# 押し戻し増加: 追撃ほど相手が離れて自然にコンボが終わる（1発ごとに+20%、上限2倍）。
COMBO_KNOCKBACK_GROWTH = 0.20
COMBO_KNOCKBACK_MAX_MULT = 2.0
# のけぞり減衰: 通常技の追撃ほど相手ののけぞりが短くなる（2発目-2F、3発目-4F、…下限3F）。
# 画面端で押し戻しが効かない時も無限コンボにならず自然に終わるための歯止め。
COMBO_HITSTUN_DECAY_FRAMES = 2
COMBO_HITSTUN_MIN_FRAMES = 3
# コンボが途切れてから表示を消すまでの猶予（フレーム）
COMBO_DISPLAY_LINGER_FRAMES = 45
# キャラ別コンボ性能（Ver.1.3.0）: cancel=ヒット時残り硬直 / scale=追撃ダメージ補正
# kb=押し戻し増加 / stun_bonus=通常技ののけぞり追加 / decay=追撃ごとののけぞり減衰
COMBO_PROFILES = {
    # KOMAI: 短く重い。補正が緩く一発が重い代わり、押し戻しが大きくすぐ離れる
    "black_jacket": {"name":"重戦車コンボ", "cancel":6, "scale_step":0.04, "scale_min":0.75,
                     "kb_growth":0.40, "kb_max":2.4, "stun_bonus":8, "decay":1,
                     "route":"弱パンチ→強パンチ／弱パンチ→弱キック→強キック／しゃがみパンチ→強キック→コマファイアー"},
    # YAJU: 標準より少し長く、ビースト化でさらに伸びる
    "blue_suit":    {"name":"野獣コンボ", "cancel":3, "scale_step":0.07, "scale_min":0.55,
                     "kb_growth":0.15, "kb_max":1.9, "stun_bonus":2, "decay":2,
                     "route":"弱パンチ→弱キック→踏み込みキック／弱パンチ→弱パンチ→強パンチ→カレーバースト"},
    # KMR: 中距離から稲妻で締める。押し戻し少なめ
    "long_coat":    {"name":"落雷コンボ", "cancel":4, "scale_step":0.08, "scale_min":0.60,
                     "kb_growth":0.10, "kb_max":1.7, "stun_bonus":3, "decay":2,
                     "route":"弱キック→踏み込みパンチ／弱パンチ→弱キック→強パンチ→稲妻"},
    # MUR: 最長。キャンセル最速・のけぞり長め、代わり補正がきつい
    "white_tshirt": {"name":"便乗コンボ", "cancel":2, "scale_step":0.12, "scale_min":0.40,
                     "kb_growth":0.08, "kb_max":1.6, "stun_bonus":4, "decay":1,
                     "route":"しゃがみパンチ→弱パンチ→弱キック／しゃがみパンチ→弱パンチ→強パンチ→腕剣・つかみ"},
    # Shankh: 基準のバランス型。カレー拳強化中はそのまま火力アップ
    "blue_glasses": {"name":"カレーコンボ", "cancel":4, "scale_step":0.10, "scale_min":0.50,
                     "kb_growth":0.20, "kb_max":2.0, "stun_bonus":1, "decay":2,
                     "route":"弱パンチ→弱キック→強パンチ／弱パンチ→弱キック→しゃがみキック→カレーバースト・フラッグ"},
    # GT: 相手は怯まないまま、短い間隔で当て続けるラッシュ型（反撃される危険と隣り合わせ）
    "beige_coat":   {"name":"高速ラッシュ", "cancel":2, "scale_step":0.06, "scale_min":0.50,
                     "kb_growth":0.05, "kb_max":1.4, "stun_bonus":0, "decay":0,
                     "route":"弱パンチ→弱パンチ→弱キック／弱パンチ→弱キック→踏み込みキック→GTドリル"},
    # GAKI: 攻撃コンボではなく、捌きを重ねるコンボ
    "gray_hoodie":  {"name":"捌きコンボ", "cancel":4, "scale_step":0.10, "scale_min":0.50,
                     "kb_growth":0.20, "kb_max":2.0, "stun_bonus":0, "decay":2,
                     "route":"弱パンチ→弱キック（0ダメージ）＋捌き成功を重ねる（10回で確定勝利）"},
    # 葛城: 刀の長い射程で刻む。素手は速い代わり射程が短い（発生・硬直は素手で短縮）
    "katana":       {"name":"斬撃コンボ", "cancel":4, "scale_step":0.11, "scale_min":0.45,
                     "kb_growth":0.18, "kb_max":1.9, "stun_bonus":0, "decay":2,
                     "route":"弱パンチ（斬撃）→弱キック→強パンチ／しゃがみパンチ→弱パンチ→斬撃波・見切り"},
    # kbtit: 弱い弱攻撃で刻んで、重い強攻撃（スタン）か槍投げで締める。押し戻し大きめ
    "spear":        {"name":"槍コンボ", "cancel":5, "scale_step":0.06, "scale_min":0.65,
                     "kb_growth":0.30, "kb_max":2.2, "stun_bonus":2, "decay":2,
                     "route":"弱パンチ（槍突き）→弱キック→強パンチ（スタン）／しゃがみパンチ→弱パンチ→槍投げ・槍大回転"},
    "gym":          {"name":"体操コンボ", "cancel":4, "scale_step":0.08, "scale_min":0.55,
                     "kb_growth":0.15, "kb_max":1.8, "stun_bonus":2, "decay":2,
                     "route":"弱パンチ→弱キック→強パンチ／しゃがみパンチ→弱パンチ→弱キック（怒り後は4本刀で高火力）"},
}
def combo_profile(char=None, beast=False):
    prof = dict(COMBO_PROFILES.get(char, COMBO_PROFILES["blue_glasses"]))
    if char == "blue_suit" and beast:
        prof.update({"name":"ビーストコンボ", "cancel":2, "scale_step":0.05, "scale_min":0.60,
                     "kb_growth":0.08, "stun_bonus":4, "decay":1})
    return prof
def combo_damage_scale(hits_so_far, char=None, beast=False):
    prof = combo_profile(char, beast)
    return max(prof["scale_min"], 1.0 - prof["scale_step"] * hits_so_far)
def combo_knockback_mult(hits_so_far, char=None, beast=False):
    prof = combo_profile(char, beast)
    return min(prof["kb_max"], 1.0 + prof["kb_growth"] * hits_so_far)
# ターゲットコンボ（分岐あり）: 同じ始動から複数の続きがある。順番通り押した時だけ硬直を中断できる。
TARGET_COMBOS = {
    "black_jacket": [["light_punch", "heavy_punch"],
                     ["light_punch", "light_kick", "heavy_kick"],
                     ["crouch_punch", "heavy_kick"]],
    "blue_suit":    [["light_punch", "light_kick", "forward_kick"],
                     ["light_punch", "light_punch", "heavy_punch"],
                     ["crouch_punch", "light_punch", "light_kick"]],
    "long_coat":    [["light_kick", "forward_punch"],
                     ["light_punch", "light_kick", "heavy_punch"],
                     ["crouch_punch", "light_kick", "heavy_punch"]],
    "white_tshirt": [["crouch_punch", "light_punch", "light_kick"],
                     ["crouch_punch", "light_punch", "heavy_punch"],
                     ["light_punch", "light_punch", "light_kick"]],
    "blue_glasses": [["light_punch", "light_kick", "heavy_punch"],
                     ["light_punch", "light_kick", "crouch_kick"],
                     ["crouch_punch", "light_punch", "light_kick"]],
    "beige_coat":   [["light_punch", "light_punch", "light_kick"],
                     ["light_punch", "light_kick", "forward_kick"],
                     ["crouch_punch", "light_punch", "light_kick"]],
    "gray_hoodie":  [["light_punch", "light_kick"],
                     ["crouch_punch", "light_punch", "light_kick"]],
    "katana":       [["light_punch", "light_kick", "heavy_punch"],
                     ["light_punch", "light_punch", "forward_punch"],
                     ["crouch_punch", "light_punch", "light_kick"]],
    "spear":        [["light_punch", "light_kick", "heavy_punch"],
                     ["light_punch", "light_punch", "heavy_kick"],
                     ["crouch_punch", "light_punch", "light_kick"]],
    "gym":          [["light_punch", "light_kick", "heavy_punch"],
                     ["light_punch", "light_punch", "heavy_kick"],
                     ["crouch_punch", "light_punch", "light_kick"]],
}
# キャンセル締め候補（表示用）: (技名, ボタン種別, ゲージ消費)
COMBO_ENDERS = {
    "black_jacket": [("コマファイアー", "m", KOMAI_FIRE_COST), ("チャージアタック", "projectile", 0),
                     ("超必殺ショルダータックル", "super", 100)],
    "blue_suit":    [("カレーバースト", "projectile", 0), ("超必殺ビースト", "u", 100),
                     ("超必殺アイスティー", "i", 100)],
    "long_coat":    [("カレーバースト", "projectile", 0), ("稲妻", "u", KMR_LIGHTNING_COST),
                     ("超必殺なめてんじゃねーぞ", "super", KMR_SUPER_MIN_GAUGE)],
    "white_tshirt": [("便乗バースト", "projectile", 0), ("つかみ", "u", MUR_COST),
                     ("ぶち込んでやるぜ", "i", MUR_COST), ("超必殺巨大弾", "super", 100)],
    "blue_glasses": [("カレーバースト", "projectile", 0), ("フラッグアタック", "i", FLAG_COST),
                     ("超必殺カレーマシンガン", "super", 100)],
    "beige_coat":   [("カレーバースト", "projectile", 0), ("GTドリル", "u", GT_DRILL_COST),
                     ("ドロップキック", "o", GT_DROPKICK_COST), ("超必殺影分身", "super", 100)],
    "gray_hoodie":  [("カレーバースト（0ダメージ）", "projectile", 0)],
    "katana":       [("斬撃波", "projectile", 0), ("見切り", "u", KATSURAGI_MIKIRI_COST),
                     ("超必殺動くと当たらないだろ！？", "super", 100)],
    "spear":        [("槍の突き波", "projectile", 0), ("槍投げ", "u", KBTIT_THROW_COST),
                     ("槍大回転", "i", KBTIT_SPIN_COST), ("超必殺おじさんだと盾に", "super", 100)],
    "gym":          [("カレーバースト", "projectile", 0), ("やめちくりバスター", "u", HIDESHI_BUSTER_COST)],
}
def target_next_options(char, history):
    """history の続きとして押せるターゲット技の一覧（分岐は複数返る）。"""
    options = []
    for route in TARGET_COMBOS.get(char, []):
        if route[:len(history)] == list(history) and len(route) > len(history):
            nxt = route[len(history)]
            if nxt not in options:
                options.append(nxt)
    return options
def clear_combo_route(state):
    state.update({"history": [], "window": 0, "cancel_window": 0, "last_kind": "",
                  "advantage": 0, "blocked": False})
def register_combo_hit(state, char, kind, blocked, clean, recovery_left, opponent_stun):
    """通常技がヒット/ガードした時に、ターゲット受付とキャンセル受付を開く。"""
    if not clean and not blocked:
        clear_combo_route(state)
        return
    history = state["history"] + [kind]
    if not any(route[:len(history)] == history for route in TARGET_COMBOS.get(char, [])):
        history = [kind] if any(route[:1] == [kind] for route in TARGET_COMBOS.get(char, [])) else []
    state["history"] = history
    state["last_kind"] = kind
    state["blocked"] = blocked
    state["advantage"] = opponent_stun - recovery_left
    state["window"] = COMBO_TARGET_WINDOW_FRAMES if target_next_options(char, history) else 0
    state["cancel_window"] = (COMBO_CANCEL_WINDOW_FRAMES
                              if ATTACKS.get(kind, {}).get("cancel") else 0)
def consume_combo_cancel(state):
    if state["cancel_window"] > 0:
        state["connection"] = "CANCEL"
        state["flash"] = 45
        state["flash_text"] = "キャンセル！"
    clear_combo_route(state)
# コンボ案内（トレーニングモード専用。通常試合・2P VS・オンラインでは呼ばない）
# トレーニングはAI戦キー配置（J/K/L/U/I/O/M/SPACE）固定なので、キー表記もそれに合わせる。
COMBO_GUIDANCE_KEYS = {
    "light_punch": "J", "heavy_punch": "Shift+J", "forward_punch": "ステップ後 前+J",
    "back_punch": "後+J", "light_kick": "K", "heavy_kick": "Shift+K",
    "forward_kick": "ステップ後 前+K", "back_kick": "後+K",
    "crouch_punch": "X+J", "crouch_kick": "X+K",
    "air_punch": "空中J", "jump_kick": "空中K", "dive_kick": "空中X+K",
    "projectile": "L", "u": "U", "i": "I", "o": "O", "m": "M", "super": "SPACE",
}
def _combo_guidance_line(text, y, color):
    surf = move_small_font.render(text, True, color)
    if surf.get_width() > 756:
        scale = 756 / surf.get_width()
        surf = pygame.transform.smoothscale(
            surf, (756, max(1, int(surf.get_height() * scale))))
    screen.blit(surf, ((800 - surf.get_width()) // 2, y))
def draw_combo_guidance_training(char, route, beast=False, barehand=False, slow=False):
    """トレーニング中だけ、画面下（操作ヘルプの上）にコンボ案内パネルを出す。

    待機中はそのキャラの推奨ルート、ターゲット/キャンセル受付中は
    現在の技・有利フレーム・次に押せる分岐・キャンセル締め候補・受付残りバーを出す。
    """
    prof = combo_profile(char, beast)
    active = route["window"] > 0 or route["cancel_window"] > 0
    panel = pygame.Rect(10, 306 if active else 330, 780, 80 if active else 56)
    bg = pygame.Surface(panel.size, pygame.SRCALPHA)
    bg.fill((4, 10, 28, 175))
    screen.blit(bg, panel.topleft)
    pygame.draw.rect(screen, (255, 205, 90) if active else (110, 170, 230), panel, 2)
    if not active:
        _combo_guidance_line(f"コンボ案内【{prof['name']}】推奨ルート", panel.y + 5,
                             (170, 225, 255))
        _combo_guidance_line(prof["route"], panel.y + 28, (255, 255, 220))
        return
    history = "→".join(ATTACKS[k]["name"] for k in route["history"] if k in ATTACKS)
    current = ATTACKS.get(route["last_kind"], {}).get("name", history)
    frame_text = (f"有利+{route['advantage']}F" if route["advantage"] >= 0
                  else f"不利{route['advantage']}F")
    if route["blocked"]:
        frame_text += "（ガード時）"
    title = f"コンボ案内【{prof['name']}】 {history or current}　{frame_text}"
    _combo_guidance_line(title, panel.y + 4, (255, 230, 120))
    next_options = target_next_options(char, route["history"]) if route["window"] > 0 else []
    if next_options:
        next_text = "次（ターゲット）：" + " ／ ".join(
            f"{ATTACKS[k]['name']}({COMBO_GUIDANCE_KEYS.get(k, '?')})" for k in next_options)
    elif not route["blocked"] and route["advantage"] > 0:
        # 目押しリンク候補: 発生が有利フレーム以内の弱技
        links = [k for k in ("light_punch", "crouch_punch", "light_kick")
                 if normal_startup(char, k, beast=beast, barehand=barehand, slow=slow) <= route["advantage"]]
        next_text = ("次（目押しリンク）：" + " ／ ".join(
            f"{ATTACKS[k]['name']}({COMBO_GUIDANCE_KEYS[k]})" for k in links)) if links else "次：—"
    else:
        next_text = "次：—"
    _combo_guidance_line(next_text, panel.y + 26, (190, 255, 205))
    if route["cancel_window"] > 0:
        enders = []
        for name, button, _cost in COMBO_ENDERS.get(char, []):
            if char == "blue_suit" and beast and button == "i":
                continue  # ビースト中はアイスティー不可
            if char == "katana" and barehand and button in ("projectile", "super"):
                continue  # 素手中は斬撃波・超必殺不可
            if char == "spear" and barehand:
                continue  # kbtit素手中は槍技・突き波・超必殺すべて不可（締め候補なし）
            enders.append(f"{name}({COMBO_GUIDANCE_KEYS.get(button, '?')})")
        cancel_text = "キャンセル締め：" + (" ／ ".join(enders) if enders else "—")
    else:
        cancel_text = "キャンセル締め：—（この技はキャンセル不可）"
    _combo_guidance_line(cancel_text, panel.y + 48, (255, 205, 170))
    # 受付残りバー（ターゲット18F / キャンセル16Fの長い方に合わせる）
    remain = max(route["window"], route["cancel_window"])
    total = max(COMBO_TARGET_WINDOW_FRAMES, COMBO_CANCEL_WINDOW_FRAMES)
    bar = pygame.Rect(panel.x + 14, panel.bottom - 9, panel.width - 28, 5)
    pygame.draw.rect(screen, (45, 55, 80), bar)
    pygame.draw.rect(screen, (255, 205, 90),
                     (bar.x, bar.y, max(0, int(bar.width * remain / total)), bar.height))
def normal_startup(char, kind, beast=False, target=False, speed_up=False, barehand=False, slow=False):
    if char == "black_jacket":
        startup = KOMAI_STARTUP.get(kind, 9)
        if speed_up:
            startup = max(2, startup // 2)
    elif char == "white_tshirt":
        startup = MUR_STARTUP.get(kind, 5)
    elif char == "beige_coat" or beast:
        startup = 2
    elif char == "katana" and barehand:
        # 素手は攻撃速度アップ（発生が速い）
        startup = max(2, ATTACKS[kind].get("startup", 5) - 1)
    elif char == "katana":
        # 刀モードは斬撃が重い代わり発生が遅い（+2F。素手との速度差を付ける）
        startup = ATTACKS[kind].get("startup", 5) + 2
    elif char == "spear" and barehand:
        # kbtit素手: 槍の重さが無い分、発生が速い（基準-1F）
        startup = max(2, ATTACKS[kind].get("startup", 5) - 1)
    elif char == "spear":
        # kbtit: 槍は射程が長い代わり発生が遅い（弱+4F、強+6F。攻撃頻度低め）
        startup = ATTACKS[kind].get("startup", 5) + (6 if kind.startswith("heavy") else 4)
    else:
        startup = ATTACKS[kind].get("startup", 5)
    if target:
        startup = min(startup, 4 if char == "black_jacket" else 3)
    if slow:
        startup = startup + 4  # 槍投げ命中で攻撃速度低下中
    return startup
def normal_recovery(char, kind, speed_up=False, barehand=False, slow=False):
    rec = ATTACKS[kind]["rec"]
    if char == "black_jacket":
        return max(7, int(rec * (0.80 if speed_up else 1.45)))
    if char == "white_tshirt":
        return max(7, int(rec * MUR_RECOVERY_MULT))
    if char == "beige_coat":
        return max(5, int(rec * GT_RECOVERY_MULT))
    if char == "katana" and barehand:
        return max(6, int(rec * 0.78))
    if char == "katana":
        rec = max(8, int(rec * 1.25))
    elif char == "spear" and barehand:
        rec = max(6, int(rec * 0.75))  # kbtit素手: 硬直も短い
    elif char == "spear":
        rec = max(10, int(rec * 1.5))  # kbtit: 硬直も長め（攻撃頻度低め）
    if slow:
        rec = int(rec * 1.4)
    return rec
def attack_reach(char, kind, barehand=False):
    # 葛城: 刀モードは斬撃の射程が長い。素手は速い代わり射程が短い
    reach = ATTACKS[kind]["reach"]
    if char == "katana":
        if barehand:
            reach = max(18, reach - (16 if "punch" in kind else 10))
        elif "punch" in kind:
            reach = reach + 18
        elif "kick" in kind:
            reach = reach + 4
    if char == "spear":
        if barehand:
            reach = max(16, reach - (20 if "punch" in kind else 12))  # 素手は射程がかなり短い
        else:
            reach = reach + (45 if "punch" in kind else 30)  # kbtit: 槍の長い射程
    return reach
PUNCH_KINDS = ("light_punch","heavy_punch","forward_punch","back_punch","air_punch")
KICK_KINDS = ("light_kick","heavy_kick","forward_kick","back_kick","jump_kick","dive_kick")
enemy_attack_kind = "light_punch"
clash_particles = []
clash_flashes = []
prev_mash_keys = set()
prev_u = False
prev_i = False
prev_o = False
prev_space = False
prev_enemy_hp = 240
prev_player_hp = 240
char_names = {"black_jacket":"KOMAI","blue_suit":"YAJU","long_coat":"KMR","white_tshirt":"MUR","blue_glasses":"Shankh","beige_coat":"GT","gray_hoodie":"GAKInoShankh","katana":"Katsuragi","spear":"kbtit","gym":"ひでし"}
stages = [
    ("station", "夜の駅", (30,30,60), (55,55,95)),
    ("classroom", "教室", (210,190,150), (150,110,70)),
    ("underwater", "海中", (10,70,130), (20,100,140)),
    ("rooftop", "屋上", (90,140,200), (110,110,120)),
    ("house", "家の前", (140,190,230), (120,160,90)),
    ("fuji_lake", "富士山と湖", (120,180,220), (60,110,160)),
    ("arena", "闘技場", (70,60,90), (100,85,70)),
    ("fire_gate", "炎の門", (90,30,20), (60,25,20)),
    ("cherry_shrine", "桜の神社", (240,190,205), (150,120,110)),
    ("rice_shrine", "田んぼの神社", (150,200,130), (90,150,70)),
    ("river_village", "川の村", (130,190,210), (80,140,90)),
    ("ruined_street", "廃墟の通り", (110,105,100), (80,75,70)),
    ("terraced_rice", "棚田", (140,205,140), (80,160,90)),
    ("snow_mountain", "雪山", (200,220,240), (235,240,250)),
    ("fuji_sunrise", "富士山の日の出", (250,180,120), (120,110,140)),
    ("old_town", "古い町並み", (200,170,140), (140,115,90)),
    ("railway", "線路", (150,190,220), (110,105,95)),
    ("skytree_station", "スカイツリーの駅", (120,180,235), (90,95,105)),
    ("house2", "住宅街の家", (140,190,230), (100,100,110)),
    ("school_stairs", "学校の階段", (120,190,240), (190,160,130)),
    ("station_entrance", "駅の入口", (150,155,165), (170,175,190)),
    ("sunset_station", "夕焼けの駅ホーム", (240,120,90), (70,65,95)),
    ("neon_alley", "ネオンの路地", (35,25,70), (45,40,80)),
    ("bamboo_forest", "竹林", (150,210,170), (110,130,90)),
    ("beach_pier", "夕日の桟橋", (250,140,90), (130,85,55)),
    ("volcano_cave", "溶岩洞窟", (70,30,25), (80,55,45)),
    ("space_station", "宇宙ステーション", (20,35,75), (55,65,90)),
    ("maple_temple", "紅葉の寺", (245,150,100), (140,125,115)),
    ("forest", "森", (90,150,90), (70,100,60)),
    ("embankment", "堤防", (140,190,220), (120,160,90)),
    ("gym", "学校の体育館", (200,170,130), (170,130,80)),
    ("festival", "夏祭り", (60,40,90), (90,70,60)),
    ("oasis", "砂漠のオアシス", (240,210,150), (220,190,120)),
    ("ice_cave", "氷の洞窟", (150,200,235), (190,225,245)),
    ("sunset_bridge", "夕日の橋", (250,150,90), (90,80,90)),
]
# ステージ背景画像: stages/<name>.png を読み込む。無い場合は単色表示にフォールバック
stage_images = {}
stage_thumbs = {}
stage_thumbs_small = {}
for stage_name, stage_jp, stage_bg, stage_ground in stages:
    try:
        stage_img = pygame.image.load(f"stages/{stage_name}.png").convert()
        # 画面全体(800x450)を埋めるcover表示: 縦横比を保って拡大し、中央で切り取る
        iw, ih = stage_img.get_size()
        scale = max(800 / iw, 450 / ih)
        stage_img = pygame.transform.smoothscale(stage_img, (max(800, round(iw * scale)), max(450, round(ih * scale))))
        cover = pygame.Surface((800, 450))
        cover.blit(stage_img, ((800 - stage_img.get_width()) // 2, (450 - stage_img.get_height()) // 2))
        stage_img = cover
        # 背景を少し暗く青寄りにして、明るく細かい背景とドット絵キャラの差を弱める
        graded = stage_img.copy()
        overlay = pygame.Surface((800, 450), pygame.SRCALPHA)
        overlay.fill((18, 24, 42, 42))
        graded.blit(overlay, (0, 0))
        stage_img = graded
        stage_images[stage_name] = stage_img
        stage_thumbs[stage_name] = pygame.transform.smoothscale(stage_img, (400, 225))
        stage_thumbs_small[stage_name] = pygame.transform.smoothscale(stage_img, (160, 90))
    except (pygame.error, FileNotFoundError):
        stage_images[stage_name] = None
        stage_thumbs[stage_name] = None
        stage_thumbs_small[stage_name] = None
# タイトル背景とロゴ (stages/title_bg.jpg, stages/title_logo.png)
title_bg_img = None
title_logo_img = None
try:
    _tb = pygame.image.load("stages/title_bg.jpg").convert()
    _iw, _ih = _tb.get_size()
    # 背景の余白: coverで拡大し、小さくしてから戻すことでぼかし、暗くする
    _bsc = max(800/_iw, 450/_ih)
    _bg = pygame.transform.smoothscale(_tb, (max(800, round(_iw*_bsc)), max(450, round(_ih*_bsc))))
    _bg = pygame.transform.smoothscale(_bg, (80, 45))
    _bg = pygame.transform.smoothscale(_bg, (800, 450))
    _bg.fill((90, 90, 110, 255), special_flags=pygame.BLEND_RGBA_MULT)
    # 本体: containで全体が800x450に収まるよう縮小（切り取りなし）
    _sc = min(800/_iw, 450/_ih)
    _fg = pygame.transform.smoothscale(_tb, (max(1, round(_iw*_sc)), max(1, round(_ih*_sc))))
    title_bg_img = _bg
    title_bg_img.blit(_fg, ((800-_fg.get_width())//2, (450-_fg.get_height())//2))
except (pygame.error, FileNotFoundError):
    pass
try:
    title_logo_img = pygame.image.load("stages/title_logo.png").convert_alpha()
except (pygame.error, FileNotFoundError):
    pass
# タイトル左右下の空きスペースに入れる写真カード（枠・傾き付きPNG）
title_left_img = None
title_right_img = None
try:
    title_left_img = pygame.image.load("stages/title_left.png").convert_alpha()
except (pygame.error, FileNotFoundError):
    pass
try:
    title_right_img = pygame.image.load("stages/title_right.png").convert_alpha()
except (pygame.error, FileNotFoundError):
    pass
def draw_stage_background():
    stage_name, stage_jp, stage_bg, stage_ground = stages[stage_select]
    if stage_images[stage_name] is not None:
        screen.blit(stage_images[stage_name], (0, 0))
    else:
        screen.fill(stage_bg)
        pygame.draw.rect(screen, stage_ground, (0, 380, 800, 70))
GROUND_Y = 380  # キャラの足元がそろう地面ライン (player_y=300 + 80)
def draw_ground_shadow(char_x, char_y):
    # 地面の楕円影。ジャンプで高いほど小さく薄くなる
    height = max(0, 300 - char_y)
    w = max(34, 76 - height // 3)
    h = max(7, 14 - height // 12)
    alpha = max(45, 125 - height // 2)
    shadow = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.ellipse(shadow, (0, 0, 0, alpha), (0, 0, w, h))
    screen.blit(shadow, (char_x + 25 - w // 2, GROUND_Y - h // 2))
def grade_character(img):
    # キャラをわずかに暗く青寄りにして背景の色味に合わせ、輪郭の影を付ける
    graded = img.copy()
    graded.fill((232, 238, 255, 255), special_flags=pygame.BLEND_RGBA_MULT)
    return graded
def blit_character(img, pos):
    # シルエットを少しずらして描き、輪郭と接地感を出す
    try:
        silhouette = pygame.mask.from_surface(img).to_surface(setcolor=(10, 10, 25, 110), unsetcolor=(0, 0, 0, 0))
        screen.blit(silhouette, (pos[0] + 3, pos[1] + 3))
    except pygame.error:
        pass
    screen.blit(img, pos)
def draw_stage_preview(index, x, y, w, h):
    stage_name, stage_jp, stage_bg, stage_ground = stages[index]
    thumb = stage_thumbs[stage_name] if w >= 400 else stage_thumbs_small[stage_name]
    if thumb is not None:
        screen.blit(thumb, (x, y))
    else:
        pygame.draw.rect(screen, stage_bg, (x, y, w, h))
        pygame.draw.rect(screen, stage_ground, (x, y + h * 5 // 6, w, h // 6))
title_mode = True
select_mode = True
select_step = 0
player_select = characters.index(player_char)
enemy_select = characters.index(enemy_char)
stage_select = 0
prev_c = False
announce_text = ""
announce_timer = 0
intro_timer = 0
ko_timer = 0
ko_angle = 0
ko_vy = 0
time_up = False
difficulty_list = ["EASY","NORMAL","HARD","ONI","INSANE","BEAST"]
mode_list = difficulty_list + ["ARCADE", "TRAINING", "2P VS", "ONLINE", "MOVE LIST"]
# --- 連戦アーケードモード ---
# 1本勝負で相手が次々変わる。自分以外の全9キャラを倒すとクリア、その後エンドレス継続可。
# HPは毎戦全回復、必殺技ゲージは持ち越し。負けたらゲームオーバー（連勝数表示）。難易度は直前に選んだ難易度。
arcade = False
arcade_streak = 0
arcade_defeated = set()
arcade_clear = False
arcade_gameover = False
arcade_carry_gauge = 0
def wins_needed():
    return 1 if arcade else 2
mode_select = difficulty_list.index(difficulty)
# --- オンライン対戦（無料・Python標準ライブラリのみ） ---
# 方式は入力同期（ロックステップ）: 両者のPCで同じ試合を計算し、毎フレーム入力だけを送り合う。
# ホストはゲーム内に中継サーバーを立てるので、別料金も別ソフトも不要。
# 同じWi-Fiならそのまま、離れた友達とはホスト側ルーターのポート開放（無料）か、
# 無料クラウドに同梱の server.py を置いてつなぐ。アカウント登録も課金もない。
# 操作は両者ともAI戦P1配置（A/D移動 Wジャンプ Xしゃがみ Sガード J/K/L U/I/O M SPACE）。
ONLINE_INPUT_DELAY = 4          # 入力遅延フレーム（約66ms）。回線が遅いと試合が少し止まって待つ
ONLINE_DEFAULT_PORT = 8765
ONLINE_BIT_LEFT = 1
ONLINE_BIT_RIGHT = 2
ONLINE_BIT_JUMP = 4
ONLINE_BIT_GUARD = 8
ONLINE_BIT_CROUCH = 16
ONLINE_BIT_PUNCH = 32
ONLINE_BIT_KICK = 64
ONLINE_BIT_PROJECTILE = 128
ONLINE_BIT_SPECIAL_U = 256
ONLINE_BIT_SPECIAL_I = 512
ONLINE_BIT_SPECIAL_O = 1024
ONLINE_BIT_KOMA = 2048
ONLINE_BIT_SUPER = 4096
ONLINE_BIT_HEAVY = 8192
ONLINE_BIT_REMATCH = 16384
ONLINE_SCRIPT_BITS = {"left": ONLINE_BIT_LEFT, "right": ONLINE_BIT_RIGHT, "jump": ONLINE_BIT_JUMP,
                      "guard": ONLINE_BIT_GUARD, "crouch": ONLINE_BIT_CROUCH, "punch": ONLINE_BIT_PUNCH,
                      "kick": ONLINE_BIT_KICK, "projectile": ONLINE_BIT_PROJECTILE,
                      "u": ONLINE_BIT_SPECIAL_U, "i": ONLINE_BIT_SPECIAL_I, "o": ONLINE_BIT_SPECIAL_O,
                      "koma": ONLINE_BIT_KOMA, "super": ONLINE_BIT_SUPER, "heavy": ONLINE_BIT_HEAVY,
                      "rematch": ONLINE_BIT_REMATCH}

def _online_parse_args(argv):
    # 起動オプション（任意）。例: py game_common_complete.py --online-role join --online-host 192.168.1.5 --online-room ABC123
    opts = {"role": "", "host": "", "port": "", "room": "", "auto": False,
            "char": -1, "stage": -1, "script": "", "quit_after": 0}
    i = 0
    while i < len(argv):
        a = argv[i]
        def _val():
            return argv[i + 1] if i + 1 < len(argv) else ""
        if a == "--online-role":
            opts["role"] = _val(); i += 1
        elif a == "--online-host":
            opts["host"] = _val(); i += 1
        elif a == "--online-port":
            opts["port"] = _val(); i += 1
        elif a == "--online-room":
            opts["room"] = _val(); i += 1
        elif a == "--online-auto":
            opts["auto"] = True
        elif a == "--online-char":
            try:
                opts["char"] = int(_val())
            except ValueError:
                pass
            i += 1
        elif a == "--online-stage":
            try:
                opts["stage"] = int(_val())
            except ValueError:
                pass
            i += 1
        elif a == "--online-script":
            opts["script"] = _val(); i += 1
        elif a == "--online-quit-after-frames":
            try:
                opts["quit_after"] = int(_val())
            except ValueError:
                pass
            i += 1
        i += 1
    return opts

ONLINE_ARGS = _online_parse_args(sys.argv[1:])
online = False                  # オンライン接続中（待ち・選択・対戦すべて）
online_setup_mode = False       # オンライン設定画面
online_waiting = False          # 相手待ち画面
online_role = "join" if ONLINE_ARGS["role"] == "join" else "host"
online_host_text = ONLINE_ARGS["host"] or "127.0.0.1"
online_port_text = ONLINE_ARGS["port"] or str(ONLINE_DEFAULT_PORT)
online_room_text = (ONLINE_ARGS["room"] or "ROOM1").upper()
online_setup_field = 0          # 0=役割 1=IP 2=ポート 3=ルーム 4=接続ボタン
online_status = ""              # 設定/モード画面に出す案内・エラー
online_client = None
online_server = None            # ホスト時にゲーム内で立てる中継サーバー
online_player = 0               # 1 or 2（サーバーが決める）
online_local_confirmed = False
online_remote_confirmed = False
online_battle_started = False
online_frame = 0
online_local_inputs = {}
online_remote_inputs = {}
online_prev_p1_bits = 0
online_prev_p2_bits = 0
online_local_rematch_queued = False
online_desync = False
online_sync_sums = {}
online_remote_sync_sums = {}
online_auto_timer = 0
online_script_ranges = []
for _part in ONLINE_ARGS["script"].split(","):
    _part = _part.strip()
    if not _part or ":" not in _part:
        continue
    _rng, _names = _part.split(":", 1)
    try:
        if "-" in _rng:
            _a, _b = _rng.split("-", 1)
            _start, _end = int(_a), int(_b)
        else:
            _start = _end = int(_rng)
    except ValueError:
        continue
    _bits = 0
    for _name in _names.split("+"):
        _bits |= ONLINE_SCRIPT_BITS.get(_name.strip(), 0)
    online_script_ranges.append((_start, _end, _bits))
if ONLINE_ARGS["auto"]:
    # テスト/自動接続用: タイトルを飛ばしてオンライン設定画面から自動でつなぐ
    title_mode = False
    select_mode = True
    select_step = 0
    online_setup_mode = True
    online_auto_timer = 15

class OnlineClient:
    """中継サーバーへの接続（online_prototype/net_client.py と同じ通信方式）。"""
    def __init__(self, host, port, room):
        self.host, self.port, self.room = host, port, room
        self.player = None
        self.connected = False
        self._sock = None
        self._inbox = queue.Queue()
        self._send_lock = threading.Lock()

    def connect(self, timeout=3.0):
        self._sock = socket.create_connection((self.host, self.port), timeout=timeout)
        self._sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self._sock.settimeout(None)
        self.connected = True
        threading.Thread(target=self._recv_loop, daemon=True).start()
        self.send({"type": "hello", "room": self.room, "name": "player"})
        return self

    def _recv_loop(self):
        buf = b""
        try:
            while True:
                data = self._sock.recv(4096)
                if not data:
                    break
                buf += data
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    if not line.strip():
                        continue
                    try:
                        msg = json.loads(line.decode("utf-8"))
                    except (ValueError, UnicodeDecodeError):
                        continue
                    if isinstance(msg, dict):
                        self._inbox.put(msg)
        except OSError:
            pass
        self.connected = False
        self._inbox.put({"type": "disconnected"})

    def send(self, obj):
        if not self.connected or self._sock is None:
            return False
        try:
            with self._send_lock:
                self._sock.sendall((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
            return True
        except OSError:
            self.connected = False
            return False

    def poll(self):
        out = []
        while True:
            try:
                out.append(self._inbox.get_nowait())
            except queue.Empty:
                return out

    def close(self):
        self.connected = False
        if self._sock is not None:
            try:
                self._sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None

class OnlineServer:
    """ホストのゲーム内で動く中継サーバー（server.py と同じ。ルームごとに2人を組み合わせる）。"""
    def __init__(self, port):
        self.port = port
        self.rooms = {}
        self.lock = threading.Lock()
        self.sock = None
        self.running = False

    def start(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("0.0.0.0", self.port))
        self.sock.listen(16)
        self.running = True
        threading.Thread(target=self._accept_loop, daemon=True).start()
        return self

    def stop(self):
        self.running = False
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None
        with self.lock:
            conns = [c for members in self.rooms.values() for c in members.values()]
            self.rooms = {}
        for c in conns:
            try:
                c.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                c.close()
            except OSError:
                pass

    def _send(self, conn, obj):
        try:
            conn.sendall((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
            return True
        except OSError:
            return False

    def _accept_loop(self):
        while self.running:
            try:
                conn, addr = self.sock.accept()
            except OSError:
                break
            conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            threading.Thread(target=self._handle, args=(conn,), daemon=True).start()

    def _handle(self, conn):
        room = None
        player = None
        buf = b""
        try:
            while self.running:
                data = conn.recv(4096)
                if not data:
                    break
                buf += data
                if len(buf) > 65536:
                    break
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    if not line.strip():
                        continue
                    try:
                        msg = json.loads(line.decode("utf-8"))
                    except (ValueError, UnicodeDecodeError):
                        continue
                    if not isinstance(msg, dict):
                        continue
                    if msg.get("type") == "hello" and player is None:
                        room = str(msg.get("room") or "ROOM1")[:32]
                        with self.lock:
                            members = self.rooms.setdefault(room, {})
                            if len(members) >= 2:
                                self._send(conn, {"type": "error", "message": "room full"})
                                return
                            player = 1 if 1 not in members else 2
                            members[player] = conn
                            both = len(members) == 2
                            conns = dict(members)
                        self._send(conn, {"type": "welcome", "player": player, "room": room})
                        if both:
                            for no, c in conns.items():
                                self._send(c, {"type": "start", "player": no, "room": room})
                        continue
                    if player is None:
                        self._send(conn, {"type": "error", "message": "send hello first"})
                        continue
                    if msg.get("type") == "ping":
                        self._send(conn, {"type": "pong", "t": msg.get("t")})
                        continue
                    msg["from"] = player
                    with self.lock:
                        opponent = self.rooms.get(room, {}).get(3 - player)
                    if opponent is not None:
                        self._send(opponent, msg)
        except OSError:
            pass
        finally:
            if room is not None and player is not None:
                with self.lock:
                    members = self.rooms.get(room, {})
                    members.pop(player, None)
                    opponent = members.get(3 - player)
                    if not members:
                        self.rooms.pop(room, None)
                if opponent is not None:
                    self._send(opponent, {"type": "opponent_left", "from": player})
            try:
                conn.close()
            except OSError:
                pass

class OnlineKeys:
    """同期した入力ビットを pygame.key.get_pressed() の代わりに読める形にしたもの。"""
    def __init__(self, p1_bits, p2_bits):
        self._map = {
            pygame.K_a: bool(p1_bits & ONLINE_BIT_LEFT),
            pygame.K_d: bool(p1_bits & ONLINE_BIT_RIGHT),
            pygame.K_w: bool(p1_bits & ONLINE_BIT_JUMP),
            pygame.K_s: bool(p1_bits & ONLINE_BIT_GUARD),
            pygame.K_x: bool(p1_bits & ONLINE_BIT_CROUCH),
            pygame.K_f: bool(p1_bits & ONLINE_BIT_PUNCH),
            pygame.K_g: bool(p1_bits & ONLINE_BIT_KICK),
            pygame.K_h: bool(p1_bits & ONLINE_BIT_PROJECTILE),
            pygame.K_r: bool(p1_bits & ONLINE_BIT_SPECIAL_U),
            pygame.K_t: bool(p1_bits & ONLINE_BIT_SPECIAL_I),
            pygame.K_y: bool(p1_bits & ONLINE_BIT_SPECIAL_O),
            pygame.K_b: bool(p1_bits & ONLINE_BIT_KOMA),
            pygame.K_LSHIFT: bool(p1_bits & ONLINE_BIT_HEAVY),
            pygame.K_SPACE: bool(p1_bits & ONLINE_BIT_SUPER),
            pygame.K_j: bool(p2_bits & ONLINE_BIT_LEFT),
            pygame.K_l: bool(p2_bits & ONLINE_BIT_RIGHT),
            pygame.K_i: bool(p2_bits & ONLINE_BIT_JUMP),
            pygame.K_k: bool(p2_bits & ONLINE_BIT_GUARD),
            P2_KEY_CROUCH: bool(p2_bits & ONLINE_BIT_CROUCH),
            pygame.K_BACKSLASH: bool(p2_bits & ONLINE_BIT_CROUCH),
            P2_KEY_PUNCH: bool(p2_bits & ONLINE_BIT_PUNCH),
            P2_KEY_KICK: bool(p2_bits & ONLINE_BIT_KICK),
            P2_KEY_PROJECTILE: bool(p2_bits & ONLINE_BIT_PROJECTILE),
            pygame.K_o: bool(p2_bits & ONLINE_BIT_SPECIAL_U),
            pygame.K_p: bool(p2_bits & ONLINE_BIT_SPECIAL_I),
            P2_KEY_SPECIAL_O: bool(p2_bits & ONLINE_BIT_SPECIAL_O),
            pygame.K_SLASH: bool(p2_bits & ONLINE_BIT_KOMA),
            pygame.K_RETURN: bool(p2_bits & ONLINE_BIT_SUPER),
            pygame.K_KP_ENTER: bool(p2_bits & ONLINE_BIT_SUPER),
            pygame.K_RSHIFT: bool(p2_bits & ONLINE_BIT_HEAVY),
        }

    def __getitem__(self, key):
        return self._map.get(key, False)

def online_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"

def online_send(obj):
    if online_client is not None:
        return online_client.send(obj)
    return False

def online_own_select_index():
    return player_select if online_player == 1 else enemy_select

def online_set_own_select(index):
    global player_select, enemy_select
    index = index % len(characters)
    if online_player == 1:
        player_select = index
    else:
        enemy_select = index
    return index

def online_disconnect(message="", to_setup=False):
    global online, online_setup_mode, online_waiting, online_battle_started, online_status
    global online_client, online_server, online_player, two_player, training
    global select_mode, select_step, title_mode, paused, move_list_mode, mode_select
    if online_client is not None:
        online_client.close()
        online_client = None
    if online_server is not None:
        online_server.stop()
        online_server = None
    online = False
    online_waiting = False
    online_battle_started = False
    online_player = 0
    online_status = message
    if message:
        print("ONLINE DISCONNECT " + message, flush=True)
    two_player = False
    training = False
    paused = False
    move_list_mode = False
    title_mode = False
    select_mode = True
    if to_setup:
        online_setup_mode = True
        select_step = 0
    else:
        online_setup_mode = False
        select_step = 0
        mode_select = mode_list.index("ONLINE")

def online_connect():
    global online, online_setup_mode, online_waiting, online_status
    global online_client, online_server, online_room_text, online_auto_timer
    room = online_room_text.strip().upper()[:32] or "ROOM1"
    online_room_text = room
    try:
        port = int(online_port_text.strip())
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError:
        online_status = "ポートは1〜65535の数字で入れてね"
        return False
    host = online_host_text.strip() or "127.0.0.1"
    try:
        if online_role == "host":
            online_server = OnlineServer(port).start()
            host = "127.0.0.1"
        online_client = OnlineClient(host, port, room).connect(timeout=3.0)
    except OSError as e:
        if online_server is not None:
            online_server.stop()
            online_server = None
        online_client = None
        online_status = f"つながりませんでした（{e.__class__.__name__}）。IP・ポート使用中・相手の起動を確認してね"
        if ONLINE_ARGS["auto"]:
            online_auto_timer = 60   # 自動接続時は少し待って再試行
        return False
    online = True
    online_setup_mode = False
    online_waiting = True
    online_status = "サーバーにつながりました。相手を待っています…"
    print(f"ONLINE CONNECT role={online_role} host={host} port={port} room={room}", flush=True)
    return True

def online_begin_select():
    global two_player, training, select_mode, select_step, online_waiting
    global online_local_confirmed, online_remote_confirmed, online_battle_started
    global online_status, online_auto_timer
    two_player = True
    training = False
    online_waiting = False
    online_battle_started = False
    online_local_confirmed = False
    online_remote_confirmed = False
    select_mode = True
    select_step = 1
    online_status = ""
    if 0 <= ONLINE_ARGS["char"] < len(characters):
        online_set_own_select(ONLINE_ARGS["char"])
    online_send({"type": "cursor", "index": online_own_select_index()})
    online_auto_timer = 20
    print(f"ONLINE SELECT START player=P{online_player}", flush=True)

def online_check_both_confirmed():
    global select_step, online_auto_timer
    if online and select_step == 1 and online_local_confirmed and online_remote_confirmed:
        select_step = 3
        online_auto_timer = 20
        if online_player == 1:
            online_send({"type": "stage_cursor", "index": stage_select})

def online_confirm_char():
    global online_local_confirmed, player_char, enemy_char
    if not online or online_local_confirmed:
        return
    online_local_confirmed = True
    if online_player == 1:
        player_char = characters[player_select]
    else:
        enemy_char = characters[enemy_select]
    online_send({"type": "select_char", "index": online_own_select_index()})
    online_check_both_confirmed()

def online_start_battle(seed):
    global player_char, enemy_char, select_mode, move_list_mode, paused
    global online_battle_started, online_frame, online_local_inputs, online_remote_inputs
    global online_prev_p1_bits, online_prev_p2_bits, online_desync
    global online_sync_sums, online_remote_sync_sums, online_local_rematch_queued
    player_char = characters[player_select]
    enemy_char = characters[enemy_select]
    random.seed(seed)
    reset_match()
    select_mode = False
    move_list_mode = False
    paused = False
    online_battle_started = True
    online_frame = 0
    online_local_inputs = {f: 0 for f in range(ONLINE_INPUT_DELAY)}
    online_remote_inputs = {f: 0 for f in range(ONLINE_INPUT_DELAY)}
    online_prev_p1_bits = 0
    online_prev_p2_bits = 0
    online_desync = False
    online_sync_sums = {}
    online_remote_sync_sums = {}
    online_local_rematch_queued = False
    print(f"ONLINE MATCH START player=P{online_player} p1={player_char} p2={enemy_char} "
          f"stage={stages[stage_select][0]} seed={seed}", flush=True)

def online_host_start_match():
    if not online or online_player != 1:
        return
    seed = random.SystemRandom().randrange(1, 2 ** 30)
    online_send({"type": "start_match", "stage": stage_select,
                 "p1_index": player_select, "p2_index": enemy_select, "seed": seed})
    online_start_battle(seed)

def online_poll():
    global online_player, online_status, player_select, enemy_select, stage_select
    global online_remote_confirmed, online_desync
    if online_client is None:
        return
    for msg in online_client.poll():
        mtype = msg.get("type")
        if mtype == "welcome":
            online_player = int(msg.get("player") or 0)
            online_status = f"あなたはP{online_player}です。相手を待っています…"
        elif mtype == "start":
            online_player = int(msg.get("player") or online_player)
            if not online_battle_started and select_step != 1:
                online_begin_select()
        elif mtype == "error":
            online_disconnect("部屋に入れませんでした（満員かも）。ルームコードを変えてみてね", to_setup=True)
            return
        elif mtype == "cursor" and not online_remote_confirmed:
            idx = int(msg.get("index") or 0) % len(characters)
            if online_player == 1:
                enemy_select = idx
            elif online_player == 2:
                player_select = idx
        elif mtype == "select_char":
            idx = int(msg.get("index") or 0) % len(characters)
            if online_player == 1:
                enemy_select = idx
            elif online_player == 2:
                player_select = idx
            online_remote_confirmed = True
            online_check_both_confirmed()
        elif mtype == "stage_cursor" and online_player == 2:
            stage_select = int(msg.get("index") or 0) % len(stages)
        elif mtype == "start_match" and online_player == 2 and not online_battle_started:
            player_select = int(msg.get("p1_index") or 0) % len(characters)
            enemy_select = int(msg.get("p2_index") or 0) % len(characters)
            stage_select = int(msg.get("stage") or 0) % len(stages)
            online_start_battle(int(msg.get("seed") or 1))
        elif mtype == "input":
            try:
                online_remote_inputs[int(msg.get("frame"))] = int(msg.get("bits") or 0)
            except (TypeError, ValueError):
                pass
        elif mtype == "sync":
            try:
                frame = int(msg.get("frame"))
            except (TypeError, ValueError):
                continue
            online_remote_sync_sums[frame] = str(msg.get("sum") or "")
            if frame in online_sync_sums and online_sync_sums[frame] != online_remote_sync_sums[frame]:
                if not online_desync:
                    print(f"ONLINE DESYNC frame={frame}", flush=True)
                online_desync = True
        elif mtype in ("bye", "opponent_left"):
            if online:
                online_disconnect("相手が切断しました")
                return
        elif mtype == "disconnected":
            if online:
                online_disconnect("接続が切れました")
                return

def online_sample_local_bits(applied_frame):
    global online_local_rematch_queued
    if online_script_ranges:
        bits = 0
        for start, end, range_bits in online_script_ranges:
            if start <= applied_frame <= end:
                bits |= range_bits
    else:
        keys = pygame.key.get_pressed()
        bits = 0
        if keys[pygame.K_a]:
            bits |= ONLINE_BIT_LEFT
        if keys[pygame.K_d]:
            bits |= ONLINE_BIT_RIGHT
        if keys[pygame.K_w]:
            bits |= ONLINE_BIT_JUMP
        if keys[pygame.K_s]:
            bits |= ONLINE_BIT_GUARD
        if keys[pygame.K_x]:
            bits |= ONLINE_BIT_CROUCH
        if keys[pygame.K_j]:
            bits |= ONLINE_BIT_PUNCH
        if keys[pygame.K_k]:
            bits |= ONLINE_BIT_KICK
        if keys[pygame.K_l]:
            bits |= ONLINE_BIT_PROJECTILE
        if keys[pygame.K_u]:
            bits |= ONLINE_BIT_SPECIAL_U
        if keys[pygame.K_i]:
            bits |= ONLINE_BIT_SPECIAL_I
        if keys[pygame.K_o]:
            bits |= ONLINE_BIT_SPECIAL_O
        if keys[pygame.K_m]:
            bits |= ONLINE_BIT_KOMA
        if keys[pygame.K_SPACE]:
            bits |= ONLINE_BIT_SUPER
        if keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]:
            bits |= ONLINE_BIT_HEAVY
        if keys[pygame.K_n] or keys[pygame.K_RETURN]:
            bits |= ONLINE_BIT_REMATCH
    if online_local_rematch_queued:
        bits |= ONLINE_BIT_REMATCH
        online_local_rematch_queued = False
    return bits

def online_state_sum():
    state = (round(player_x, 2), round(player_y, 2), round(enemy_x, 2), round(enemy_y, 2),
             round(player_hp, 2), round(enemy_hp, 2), round(super_gauge, 2),
             round(enemy_super_gauge, 2), player_wins, enemy_wins, time_left,
             intro_timer, attack_timer, p2_attack_timer, bool(game_over),
             player_invuln_timer, enemy_invuln_timer,
             combo_count, combo_damage, combo_active,
             p2_combo_count, p2_combo_damage, p2_combo_active,
             tuple(p1_route["history"]), p1_route["window"], p1_route["cancel_window"],
             tuple(p2_route["history"]), p2_route["window"], p2_route["cancel_window"],
             p1_buffered_kind, p1_buffer_timer, p2_buffered_kind, p2_buffer_timer,
             player_stun, enemy_stun,
             katsuragi_barehand, katsuragi_sword_x, katsuragi_mikiri_timer,
             katsuragi_super_state, katsuragi_super_charge,
             enemy_katsuragi_barehand, enemy_katsuragi_sword_x,
             enemy_katsuragi_mikiri_timer, enemy_katsuragi_super_state,
             enemy_katsuragi_super_charge,
             tuple(kbtit_spear) if kbtit_spear else None, kbtit_barehand,
             kbtit_plant_timer, kbtit_plant_pending, kbtit_spin_timer, kbtit_super_timer,
             tuple(enemy_kbtit_spear) if enemy_kbtit_spear else None, enemy_kbtit_barehand,
             enemy_kbtit_plant_timer, enemy_kbtit_plant_pending,
             enemy_kbtit_spin_timer, enemy_kbtit_super_timer,
             tuple(tuple(_sp) for _sp in kbtit_super_spears),
             player_slow_timer, enemy_slow_timer,
             hideshi_rage, hideshi_buster_timer, enemy_hideshi_rage, enemy_hideshi_buster_timer)
    return hashlib.md5(repr(state).encode("utf-8")).hexdigest()[:12]

def online_prepare_frame():
    """対戦1フレーム分の入力をそろえる。切断/終了なら None を返す。"""
    global online_frame, online_prev_p1_bits, online_prev_p2_bits, request_rematch
    global p2_symbol_held, running, online_desync
    if ONLINE_ARGS["quit_after"] and online_frame >= ONLINE_ARGS["quit_after"]:
        result = {"player": online_player, "frame": online_frame,
                  "player_x": round(player_x, 2), "player_y": round(player_y, 2),
                  "enemy_x": round(enemy_x, 2), "enemy_y": round(enemy_y, 2),
                  "player_hp": round(player_hp, 2), "enemy_hp": round(enemy_hp, 2),
                  "player_wins": player_wins, "enemy_wins": enemy_wins,
                  "desync": online_desync, "sum": online_state_sum()}
        print("ONLINE_RESULT " + json.dumps(result, ensure_ascii=False), flush=True)
        running = False
        return None
    future = online_frame + ONLINE_INPUT_DELAY
    bits = online_sample_local_bits(future)
    online_local_inputs[future] = bits
    online_send({"type": "input", "frame": future, "bits": bits})
    if online_frame % 60 == 0:
        total = online_state_sum()
        online_sync_sums[online_frame] = total
        online_send({"type": "sync", "frame": online_frame, "sum": total})
        if (online_frame in online_remote_sync_sums
                and online_remote_sync_sums[online_frame] != total):
            if not online_desync:
                print(f"ONLINE DESYNC frame={online_frame}", flush=True)
            online_desync = True
    deadline = time.time() + 15.0
    while online_frame not in online_remote_inputs:
        online_poll()
        if not online or not online_battle_started:
            return None
        if online_frame in online_remote_inputs:
            break
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
                return None
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                online_send({"type": "bye"})
                online_disconnect("切断しました")
                return None
        if time.time() > deadline:
            online_disconnect("相手からの応答がありません（回線が切れたかも）")
            return None
        time.sleep(0.001)
    local_bits = online_local_inputs.get(online_frame, 0)
    remote_bits = online_remote_inputs.get(online_frame, 0)
    if online_player == 1:
        p1_bits, p2_bits = local_bits, remote_bits
    else:
        p1_bits, p2_bits = remote_bits, local_bits
    if game_over and not training:
        edge = (p1_bits & ~online_prev_p1_bits) | (p2_bits & ~online_prev_p2_bits)
        if edge & (ONLINE_BIT_REMATCH | ONLINE_BIT_PUNCH):
            request_rematch = True
    online_prev_p1_bits = p1_bits
    online_prev_p2_bits = p2_bits
    online_frame += 1
    if online_frame % 300 == 0:
        cutoff = online_frame - 180
        for store in (online_local_inputs, online_remote_inputs):
            for f in [f for f in store if f < cutoff]:
                del store[f]
    p2_symbol_held = set()
    if p2_bits & ONLINE_BIT_PUNCH:
        p2_symbol_held.add(";")
    if p2_bits & ONLINE_BIT_KICK:
        p2_symbol_held.add(":")
    if p2_bits & ONLINE_BIT_PROJECTILE:
        p2_symbol_held.add("]")
    if p2_bits & ONLINE_BIT_SPECIAL_O:
        p2_symbol_held.add("@")
    if p2_bits & ONLINE_BIT_CROUCH:
        p2_symbol_held.add("¥")
    if p2_bits & ONLINE_BIT_KOMA:
        p2_symbol_held.add("/")
    return OnlineKeys(p1_bits, p2_bits)

def online_auto_update():
    global online_auto_timer, stage_select
    if not ONLINE_ARGS["auto"]:
        return
    if online_setup_mode:
        online_auto_timer -= 1
        if online_auto_timer <= 0:
            online_connect()
    elif online and select_mode and select_step == 1 and not online_local_confirmed:
        online_auto_timer -= 1
        if online_auto_timer <= 0:
            if 0 <= ONLINE_ARGS["char"] < len(characters):
                online_set_own_select(ONLINE_ARGS["char"])
            online_confirm_char()
    elif online and select_mode and select_step == 3 and online_player == 1 and not online_battle_started:
        online_auto_timer -= 1
        if online_auto_timer <= 0:
            if 0 <= ONLINE_ARGS["stage"] < len(stages):
                stage_select = ONLINE_ARGS["stage"] % len(stages)
                online_send({"type": "stage_cursor", "index": stage_select})
            online_host_start_match()

ONLINE_FIELD_RECTS = [pygame.Rect(190, 104, 420, 44), pygame.Rect(190, 164, 420, 44),
                      pygame.Rect(190, 224, 420, 44), pygame.Rect(190, 284, 420, 44),
                      pygame.Rect(300, 340, 200, 44)]

def online_setup_next_field(step):
    global online_setup_field
    field = online_setup_field
    for _ in range(5):
        field = (field + step) % 5
        if field == 1 and online_role == "host":
            continue
        break
    online_setup_field = field

def online_setup_mode_off():
    global online_setup_mode, select_mode, select_step, mode_select
    online_setup_mode = False
    select_mode = True
    select_step = 0
    mode_select = mode_list.index("ONLINE")

def draw_online_setup():
    draw_stage_background()
    overlay = pygame.Surface((800, 450), pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 190))
    screen.blit(overlay, (0, 0))
    title = glow_text("ONLINE", mode_title_font, (255, 255, 255))
    screen.blit(title, ((800 - title.get_width()) // 2, 12))
    draw_mouse_back_button("← 戻る")
    labels = ["役割", "相手のIPアドレス", "ポート", "ルームコード", ""]
    values = [
        "部屋を作る HOST" if online_role == "host" else "部屋に入る JOIN",
        f"あなたのIP: {online_local_ip()}（友達に伝える）" if online_role == "host" else online_host_text,
        online_port_text,
        online_room_text,
        "接続する",
    ]
    for i, rect in enumerate(ONLINE_FIELD_RECTS):
        selected = i == online_setup_field
        disabled = i == 1 and online_role == "host"
        pygame.draw.rect(screen, (80, 80, 20) if selected else (16, 28, 58), rect)
        pygame.draw.rect(screen, (255, 220, 0) if selected else (90, 140, 220), rect, 3 if selected else 2)
        if labels[i]:
            lab = move_small_font.render(labels[i], True, (205, 248, 255))
            screen.blit(lab, (rect.x - lab.get_width() - 12, rect.centery - lab.get_height() // 2))
        col = (150, 160, 175) if disabled else (255, 255, 255)
        val = small_font.render(values[i] + ("|" if selected and i in (1, 2, 3) and not disabled else ""), True, col)
        screen.blit(val, (rect.centerx - val.get_width() // 2, rect.centery - val.get_height() // 2))
    lines = [
        "料金はかかりません。自分のPC同士で直接つなぎます（アカウント不要）",
        "同じWi-Fi: HOSTのIPをJOIN側に入力　離れた友達: HOST側でポート開放が必要",
        "↑↓/Tab: 項目　←→: 役割切替　文字入力/BackSpace/Del: 編集　Enter: 接続　Esc: 戻る",
    ]
    if online_status:
        lines.insert(0, online_status)
    y = 390
    for line in lines[:4]:
        t = move_small_font.render(line, True, (255, 240, 190) if line == online_status else (205, 248, 255))
        blit_centered_fit(t, y)
        y += 14
    present_frame()

def draw_online_waiting():
    draw_stage_background()
    overlay = pygame.Surface((800, 450), pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 190))
    screen.blit(overlay, (0, 0))
    title = glow_text("ONLINE", mode_title_font, (255, 255, 255))
    screen.blit(title, ((800 - title.get_width()) // 2, 40))
    draw_mouse_back_button("← キャンセル")
    lines = [online_status or "相手を待っています…",
             f"ルームコード: {online_room_text}　ポート: {online_port_text}"]
    if online_role == "host":
        lines.append(f"友達に伝えるIP: {online_local_ip()}")
        lines.append("友達は ONLINE → 部屋に入る JOIN で、このIPとルームコードを入れてね")
    lines.append("操作は両者とも A/D移動 Wジャンプ Xしゃがみ Sガード J/K/L U/I/O M SPACE")
    lines.append("Esc: キャンセル")
    y = 170
    for line in lines:
        t = small_font.render(line, True, (255, 255, 255))
        blit_centered_fit(t, y)
        y += 38
    present_frame()

MAX_HP = 240  # 通常キャラのHP
KOMAI_MAX_HP = 300  # KOMAIだけHP多め（重い一撃・遅い代わりにタフ）
GT_MAX_HP = 205     # GTはHP少なめ（攻撃速度が糞速い代わり）
KMR_MAX_HP = 280    # KMRはHP多め（攻撃力も高め）
# GAKInoShankhはHP100（GAKI_MAX_HP、攻撃力0のネタキャラ）
def max_hp_for(char):
    if char == "black_jacket":
        return KOMAI_MAX_HP
    if char == "beige_coat":
        return GT_MAX_HP
    if char == "long_coat":
        return KMR_MAX_HP
    if char == "gray_hoodie":
        return GAKI_MAX_HP
    if char == "gym":
        return HIDESHI_MAX_HP
    return MAX_HP
def player_max_hp():
    # YAJUビースト化中は最大HPも6割（144）。戻れないので試合中ずっとこのまま
    if player_char == "blue_suit" and yaju_beast:
        return max(1, int(round(MAX_HP * YAJU_BEAST_HP_RATIO)))
    return max_hp_for(player_char)
def enemy_max_hp():
    if enemy_char == "blue_suit" and enemy_yaju_beast:
        return max(1, int(round(MAX_HP * YAJU_BEAST_HP_RATIO)))
    return max_hp_for(enemy_char)
paused = False
pause_select = 0
pause_snapshot = None
pause_options = ["RESUME","MOVE LIST","HITBOX","MAIN MENU","CHARACTER SELECT","TITLE"]
round_end_timer = 0
request_rematch = False
match_end_lock_timer = 0  # 試合終了後、約3秒間はキー（と次戦クリック）を受け付けない
def match_end_input_locked():
    """2本先取が決まった直後から3秒間だけ入力を止める。
    勝敗カウント前（round_counted=False）の決定ラウンド終了フレームも含めることで、
    N/Esc等を先行入力して次戦・メニューへ飛ぶのを防ぐ。"""
    if training or not game_over:
        return False
    if match_end_lock_timer > 0:
        return True
    if round_counted:
        return False
    player_ratio = player_hp / player_max_hp()
    enemy_ratio = enemy_hp / enemy_max_hp()
    return ((player_ratio > enemy_ratio and player_wins >= 1)
            or (enemy_ratio > player_ratio and enemy_wins >= 1))
def go_main_menu(step=0):
    global select_mode,select_step,paused,player_select,enemy_select,mode_select
    select_mode = True
    select_step = step
    paused = False
    player_select = characters.index(player_char)
    enemy_select = characters.index(enemy_char)
    mode_select = mode_list.index("2P VS") if two_player else mode_list.index("TRAINING") if training else difficulty_list.index(difficulty)
def draw_pause():
    if pause_snapshot is not None:
        screen.blit(pause_snapshot,(0,0))
    overlay = pygame.Surface((800,450), pygame.SRCALPHA)
    overlay.fill((0,0,0,185))
    screen.blit(overlay,(0,0))
    title = glow_text("P A U S E",pause_title_font,(255,255,255))
    screen.blit(title,((800-title.get_width())//2,42))
    for i,name in enumerate(pause_options):
        if name == "HITBOX":
            name = "HITBOX: " + ("ON" if show_hitboxes else "OFF")
        y = 104 + i*42
        col = (255,220,0) if i == pause_select else (255,255,255)
        t = glow_text(name,pause_font,col,(255,180,0) if i==pause_select else (0,120,200))
        pos = ((800-t.get_width())//2,y)
        if i == pause_select:
            draw_selection_bar(t, pos, 380, 40)
        screen.blit(t,pos)
    draw_mouse_back_button()
    g = guide_font.render("W/S・I/K or ARROWS / MOUSE: SELECT   F/; / ENTER / CLICK: OK   G/: / Esc / RIGHT-CLICK: BACK" if two_player else "W/S or ARROWS / MOUSE: SELECT   J / ENTER / CLICK: OK   K / Esc / RIGHT-CLICK: BACK",True,(255,255,180))
    blit_centered_fit(g,372)
    present_frame()

def reset_match():
    global player_x,player_y,velocity_y,on_ground,enemy_x,enemy_y,enemy_velocity_y,enemy_on_ground
    global player_hp,enemy_hp,game_over,time_left,frame_count,round_counted,player_wins,enemy_wins
    global enemy_timer,enemy_attack,curry_active,enemy_curry_active,curry_cooldown,hitstop,shake
    global enemy_stun,player_stun,attack_timer,enemy_vx,player_vx,combo_count,combo_damage,combo_timer,damage_popups
    global combo_active,p2_combo_count,p2_combo_damage,p2_combo_timer,p2_combo_active
    global dive_kick_active,dive_kick_hit_done,enemy_dive_active,enemy_dive_hit_done
    clear_yaju_state()
    player_x=100; player_y=300; velocity_y=0; on_ground=True
    enemy_x=650; enemy_y=300; enemy_velocity_y=0; enemy_on_ground=True
    player_hp=player_max_hp(); enemy_hp=enemy_max_hp(); game_over=False; time_left=99; frame_count=0; round_counted=False
    player_wins=0; enemy_wins=0; enemy_timer=0; enemy_attack=1
    curry_active=False; enemy_curry_active=False; curry_cooldown=0; hitstop=0; shake=0
    enemy_stun=0; player_stun=0; attack_timer=0; enemy_vx=0; player_vx=0
    global player_invuln_timer, enemy_invuln_timer, player_wakeup_invuln, enemy_wakeup_invuln
    player_invuln_timer=0; enemy_invuln_timer=0; player_wakeup_invuln=False; enemy_wakeup_invuln=False
    dive_kick_active=False; dive_kick_hit_done=False; enemy_dive_active=False; enemy_dive_hit_done=False
    combo_count=0; combo_damage=0; combo_timer=0; combo_active=False; damage_popups=[]
    p2_combo_count=0; p2_combo_damage=0; p2_combo_timer=0; p2_combo_active=False
    clear_combo_route(p1_route); clear_combo_route(p2_route)
    p1_route["connection"]=""; p2_route["connection"]=""
    p1_buffered_kind=""; p1_buffer_timer=0; p2_buffered_kind=""; p2_buffer_timer=0
    global announce_text,announce_timer,intro_timer,time_up,ko_timer,ko_angle,ko_vy,round_end_timer,match_end_lock_timer,request_rematch
    global shankh_parry_timer,parry_cooldown,parry_success_timer,flag_timer,flag_hit_done,flag_cooldown
    global curry_fist_timer,super_gauge,enemy_super_gauge,super_timer,super_hits,curry_rain,skill_text,skill_text_timer,curry_pose_timer
    global enemy_flag_timer,enemy_flag_hit_done,enemy_flag_cooldown,enemy_curry_fist_timer,enemy_super_timer,enemy_super_hits,enemy_curry_rain,enemy_skill_cooldown
    global cutin_timer,cutin_owner,clash_particles,clash_flashes,enemy_curry_pose_timer
    shankh_parry_timer=0; parry_cooldown=0; parry_success_timer=0; flag_timer=0; flag_hit_done=False; flag_cooldown=0
    curry_fist_timer=0; super_gauge=0; enemy_super_gauge=0; super_timer=0; super_hits=0; curry_rain=[]; skill_text=""; skill_text_timer=0; curry_pose_timer=0
    enemy_flag_timer=0; enemy_flag_hit_done=False; enemy_flag_cooldown=0; enemy_curry_fist_timer=0; enemy_super_timer=0; enemy_super_hits=0; enemy_curry_rain=[]; enemy_skill_cooldown=0; enemy_curry_pose_timer=0
    cutin_timer=0; cutin_owner=""; clash_particles=[]; clash_flashes=[]
    clear_mur_state()
    clear_komai_state()
    clear_gt_state()
    clear_kmr_state()
    clear_yaju_state()
    clear_gaki_state()
    clear_katsuragi_state()
    clear_kbtit_state()
    clear_hideshi_state()
    global p2_guarding,p2_crouching,p2_guard_frames,p2_prev_guarding,p2_just_guard
    global p2_attack_timer,p2_attack_kind,p2_pending_kind,p2_pending_timer,p2_jump_used
    global p2_punch_pressed,p2_kick_pressed
    global p2_tap_timer,p2_tap_direction,p2_curry_pressed,p2_curry_cooldown,p2_super_buffer
    global enemy_parry_timer,enemy_parry_cooldown,enemy_gaki_threat_button,enemy_gaki_threat_damage,enemy_gaki_threat_attempted
    p2_guarding=False; p2_crouching=False; p2_guard_frames=0; p2_prev_guarding=False; p2_just_guard=False
    p2_attack_timer=0; p2_attack_kind=""; p2_pending_kind=""; p2_pending_timer=0; p2_jump_used=False
    p2_punch_pressed=False; p2_kick_pressed=False
    p2_tap_timer=0; p2_tap_direction=0; p2_curry_pressed=False; p2_curry_cooldown=0; p2_super_buffer=0
    enemy_parry_timer=0; enemy_parry_cooldown=0
    enemy_gaki_threat_button=""; enemy_gaki_threat_damage=0; enemy_gaki_threat_attempted=False
    announce_text="ROUND 1"; announce_timer=90; intro_timer=90; time_up=False; ko_timer=0; ko_angle=0; ko_vy=0; round_end_timer=0; match_end_lock_timer=0; request_rematch=False

def draw_outlined_text(text, fnt, color, outline, center, width=5):
    base = fnt.render(text, True, color)
    edge = fnt.render(text, True, outline)
    x = center[0] - base.get_width() // 2
    y = center[1] - base.get_height() // 2
    for dx in range(-width, width + 1, 2):
        for dy in range(-width, width + 1, 2):
            if dx or dy:
                screen.blit(edge, (x + dx, y + dy + 3))
    screen.blit(base, (x, y))
    return base.get_rect(topleft=(x, y))

# --- 対戦HUD（参考画像風: 顔アイコン / 斜めHPバー / 中央タイマー / 下部SPECIAL） ---
portrait_cache = {}
def get_portrait(char, enemy=False):
    key = (char, enemy)
    if key in portrait_cache:
        return portrait_cache[key]
    img = get_2p_image(char, "idle") if enemy else sprites[char]["idle"]
    bbox = img.get_bounding_rect(min_alpha=8)
    if bbox.width == 0 or bbox.height == 0:
        bbox = img.get_rect()
    # 頭から肩までが入る正方形を切り取る
    size = max(40, min(bbox.width, int(bbox.height * 0.50)))
    left = max(0, min(img.get_width() - size, bbox.centerx - size // 2))
    top = max(0, min(img.get_height() - size, bbox.top - 4))
    crop = img.subsurface((left, top, size, size)).copy()
    if enemy:
        crop = pygame.transform.flip(crop, True, False)
    crop = pygame.transform.smoothscale(crop, (76, 76))
    surf = pygame.Surface((76, 76), pygame.SRCALPHA)
    # P1は青、P2は赤のグラデーション背景
    for y in range(76):
        t = y / 75
        col = (int(18 + 25*t), int(35 + 30*t), int(95 - 35*t)) if not enemy else (int(95 - 35*t), int(25 + 20*t), int(30 + 25*t))
        pygame.draw.line(surf, col, (0, y), (76, y))
    surf.blit(crop, (0, 0))
    # 内側下の角を斜めに落とす
    mask = pygame.Surface((76, 76), pygame.SRCALPHA)
    pts = [(0,0),(76,0),(76,76),(12,76),(0,64)] if enemy else [(0,0),(76,0),(76,64),(64,76),(0,76)]
    pygame.draw.polygon(mask, (255,255,255,255), pts)
    surf.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    portrait_cache[key] = surf
    return surf

def draw_hp_bar(x, y, hp, enemy=False, max_hp=MAX_HP):
    ratio = max(0.0, min(1.0, hp / max_hp))
    w, h, slant = 262, 24, 12
    if not enemy:
        outer = [(x,y),(x+w,y),(x+w-slant,y+h),(x,y+h)]
        inner = [(x+4,y+4),(x+w-5,y+4),(x+w-slant-3,y+h-4),(x+4,y+h-4)]
    else:
        outer = [(x+slant,y),(x+w,y),(x+w,y+h),(x,y+h)]
        inner = [(x+slant+3,y+4),(x+w-4,y+4),(x+w-4,y+h-4),(x+5,y+h-4)]
    pygame.draw.polygon(screen, (12,12,18), outer)
    pygame.draw.polygon(screen, (55,8,12), inner)
    inner_w = w - 13
    fill_w = inner_w * ratio
    if fill_w > 2:
        if not enemy:
            fill = [(x+4,y+4),(x+4+fill_w,y+4),(x+4+fill_w-slant*ratio,y+h-4),(x+4,y+h-4)]
            hi = [(x+4,y+4),(x+4+fill_w,y+4),(x+4+fill_w-slant*ratio*0.35,y+10),(x+4,y+10)]
            lo = [(x+4,y+h-9),(x+4+fill_w-slant*ratio*0.75,y+h-9),(x+4+fill_w-slant*ratio,y+h-4),(x+4,y+h-4)]
        else:
            fill = [(x+w-4-fill_w,y+4),(x+w-4,y+4),(x+w-4,y+h-4),(x+w-4-fill_w+slant*ratio,y+h-4)]
            hi = [(x+w-4-fill_w,y+4),(x+w-4,y+4),(x+w-4,y+10),(x+w-4-fill_w+slant*ratio*0.35,y+10)]
            lo = [(x+w-4-fill_w+slant*ratio*0.75,y+h-9),(x+w-4,y+h-9),(x+w-4,y+h-4),(x+w-4-fill_w+slant*ratio,y+h-4)]
        # HPが減ると黄色→赤に変わって危険が一目で分かる
        if ratio <= 0.25:
            fill_col, hi_col, lo_col = (235,45,35), (255,170,140), (160,25,25)
        elif ratio <= 0.5:
            fill_col, hi_col, lo_col = (245,180,30), (255,235,150), (190,120,20)
        else:
            fill_col, hi_col, lo_col = (190,232,32), (250,255,150), (125,195,28)
        pygame.draw.polygon(screen, fill_col, fill)
        pygame.draw.polygon(screen, hi_col, hi)
        pygame.draw.polygon(screen, lo_col, lo)
    pygame.draw.polygon(screen, (225,232,240), outer, 3)
    accent = (35,120,255) if not enemy else (235,35,45)
    pygame.draw.line(screen, accent, (outer[3][0]+2, y+h+3), (outer[2][0]-2, y+h+3), 3)

def draw_special_gauge(x, y, gauge, enemy=False):
    gauge = max(0.0, min(100.0, gauge))
    w, h = 212, 19
    if not enemy:
        outer = [(x,y),(x+w-20,y),(x+w,y+h//2),(x+w-20,y+h),(x,y+h)]
    else:
        outer = [(x+20,y),(x+w,y),(x+w,y+h),(x+20,y+h),(x,y+h//2)]
    pygame.draw.polygon(screen, (8,10,18), outer)
    # 10分割のセル。P1は青を左から、P2は赤を右から溜める
    for i in range(10):
        cell_ratio = max(0.0, min(1.0, gauge/10 - i))
        if not enemy:
            cx = x + 5 + i*19
            cell = [(cx,y+4),(cx+15,y+4),(cx+18,y+h-4),(cx+3,y+h-4)]
            fill_cell = [(cx,y+4),(cx+15*cell_ratio,y+4),(cx+3+15*cell_ratio,y+h-4),(cx+3,y+h-4)]
            base, hi = (20,145,255), (150,225,255)
        else:
            cx = x + w - 23 - i*19
            cell = [(cx,y+4),(cx+15,y+4),(cx+12,y+h-4),(cx-3,y+h-4)]
            fill_cell = [(cx+15-15*cell_ratio,y+4),(cx+15,y+4),(cx+12,y+h-4),(cx+12-15*cell_ratio,y+h-4)]
            base, hi = (235,35,35), (255,150,120)
        pygame.draw.polygon(screen, (28,34,52), cell)
        if cell_ratio > 0:
            flash = gauge >= 100 and (pygame.time.get_ticks()//180) % 2 == 0
            pygame.draw.polygon(screen, (255,220,60) if flash else base, fill_cell)
            pygame.draw.line(screen, hi, fill_cell[0], fill_cell[1], 2)
    pygame.draw.polygon(screen, (220,228,238), outer, 2)

def draw_battle_hud():
    # 明るいステージでもHP・ゲージが読めるよう、上下に半透明の暗い帯を敷く
    for band_rect in ((0, 0, 800, 96), (0, 388, 800, 62)):
        band = pygame.Surface((band_rect[2], band_rect[3]), pygame.SRCALPHA)
        band.fill((4, 8, 22, 115))
        screen.blit(band, band_rect[:2])
    # 顔アイコン
    screen.blit(get_portrait(player_char, False), (6, 6))
    screen.blit(get_portrait(enemy_char, True), (718, 6))
    pygame.draw.polygon(screen, (225,232,240), [(6,6),(82,6),(82,70),(70,82),(6,82)], 3)
    pygame.draw.polygon(screen, (225,232,240), [(718,6),(794,6),(794,82),(730,82),(718,70)], 3)
    pygame.draw.line(screen, (35,120,255), (8,85), (68,85), 3)
    pygame.draw.line(screen, (235,35,45), (732,85), (792,85), 3)
    # P1 / P2 ラベルと斜めHPバー
    draw_outlined_text("P1", hud_label_font, (255,255,255), (10,55,150), (108,21), 3)
    draw_outlined_text("P2", hud_label_font, (255,255,255), (150,15,25), (684,21), 3)
    draw_hp_bar(88, 34, player_hp, False, player_max_hp())
    draw_hp_bar(450, 34, enemy_hp, True, enemy_max_hp())
    # 名前とラウンド取得数（青/赤ピップ）
    p1_name = hud_name_font.render(char_names[player_char], True, (235,245,255))
    screen.blit(p1_name, (92, 64))
    p2_label = char_names[enemy_char] + " 2P"
    p2_name = hud_name_font.render(p2_label, True, (255,225,230))
    screen.blit(p2_name, (708 - p2_name.get_width(), 64))
    for i in range(2):
        pygame.draw.rect(screen, (35,160,255) if i < player_wins else (35,45,70), (92 + i*18, 82, 14, 7))
        pygame.draw.rect(screen, (220,230,240), (92 + i*18, 82, 14, 7), 1)
        pygame.draw.rect(screen, (255,45,55) if i < enemy_wins else (70,35,42), (694 - i*18, 82, 14, 7))
        pygame.draw.rect(screen, (220,230,240), (694 - i*18, 82, 14, 7), 1)
    # 中央タイマー（八角形）とROUNDリボン
    timer_pts = [(366,5),(434,5),(449,20),(449,48),(434,63),(366,63),(351,48),(351,20)]
    pygame.draw.polygon(screen, (8,8,14), timer_pts)
    pygame.draw.polygon(screen, (255,190,35), timer_pts, 3)
    pygame.draw.polygon(screen, (120,75,15), [(369,10),(431,10),(443,22),(443,46),(431,58),(369,58),(357,46),(357,22)], 1)
    draw_outlined_text(str(max(0, time_left)), hud_timer_font, (255,255,255), (0,0,0), (400,34), 3)
    pygame.draw.polygon(screen, (150,12,22), [(346,63),(454,63),(443,82),(357,82)])
    pygame.draw.polygon(screen, (255,190,35), [(346,63),(454,63),(443,82),(357,82)], 2)
    round_no = min(3, player_wins + enemy_wins + 1)
    draw_outlined_text(f"ROUND {round_no}", hud_round_font, (255,225,90), (70,0,0), (400,73), 2)
    mode_text = hud_name_font.render(f"ONLINE P{online_player}" if online else "2P VS" if two_player else "TRAINING" if training else f"ARCADE {arcade_streak}連勝 {difficulty}" if arcade else difficulty, True, (225,235,245))
    screen.blit(mode_text, ((800 - mode_text.get_width())//2, 86))
    # 下部SPECIALゲージ（P1左・青 / P2右・赤）
    draw_outlined_text("P1", hud_special_font, (255,255,255), (10,55,150), (62,393), 2)
    draw_outlined_text("P2", hud_special_font, (255,255,255), (150,15,25), (738,393), 2)
    draw_special_gauge(48, 402, super_gauge, False)
    draw_special_gauge(540, 402, enemy_super_gauge, True)
    sp1 = hud_special_font.render("SPECIAL" + (" MAX!" if super_gauge >= 100 else ""), True, (255,225,90) if super_gauge >= 100 else (240,245,255))
    screen.blit(sp1, (50, 424))
    sp2_text = ("MAX! " if enemy_super_gauge >= 100 else "") + "SPECIAL"
    sp2 = hud_special_font.render(sp2_text, True, (255,225,90) if enemy_super_gauge >= 100 else (240,245,255))
    screen.blit(sp2, (750 - sp2.get_width(), 424))
    # KOMAIの疲労ゲージ（MAXで息切れスタン3秒）
    if player_char == "black_jacket":
        pygame.draw.rect(screen, (12,12,18), (92, 100, 182, 13))
        fw = int(178 * max(0.0, min(1.0, komai_fatigue / 100)))
        fcol = (255,60,40) if komai_fatigue >= 75 else (255,160,40) if komai_fatigue >= 45 else (120,220,90)
        if fw > 0:
            pygame.draw.rect(screen, fcol, (94, 102, fw, 9))
        pygame.draw.rect(screen, (225,232,240), (92, 100, 182, 13), 2)
        ft = hud_name_font.render("FATIGUE", True, (255,235,200))
        screen.blit(ft, (278, 99))
    if enemy_char == "black_jacket":
        pygame.draw.rect(screen, (12,12,18), (526, 100, 182, 13))
        fw = int(178 * max(0.0, min(1.0, enemy_komai_fatigue / 100)))
        fcol = (255,60,40) if enemy_komai_fatigue >= 75 else (255,160,40) if enemy_komai_fatigue >= 45 else (120,220,90)
        if fw > 0:
            pygame.draw.rect(screen, fcol, (704 - fw, 102, fw, 9))
        pygame.draw.rect(screen, (225,232,240), (526, 100, 182, 13), 2)
        ft = hud_name_font.render("FATIGUE", True, (255,235,200))
        screen.blit(ft, (522 - ft.get_width(), 99))
    # GAKIの捌きゲージ（10回成功で自動超必殺）
    if player_char == "gray_hoodie":
        for i in range(GAKI_SABAKI_MAX):
            pygame.draw.rect(screen, (90, 230, 255) if i < player_sabaki_count else (35, 45, 70), (92 + i * 18, 100, 14, 10))
            pygame.draw.rect(screen, (225, 232, 240), (92 + i * 18, 100, 14, 10), 1)
        st = hud_name_font.render(f"SABAKI {player_sabaki_count}/{GAKI_SABAKI_MAX}", True, (200, 245, 255))
        screen.blit(st, (278, 99))
    if enemy_char == "gray_hoodie":
        for i in range(GAKI_SABAKI_MAX):
            pygame.draw.rect(screen, (255, 120, 200) if i < enemy_sabaki_count else (70, 35, 55), (694 - i * 18, 100, 14, 10))
            pygame.draw.rect(screen, (225, 232, 240), (694 - i * 18, 100, 14, 10), 1)
        st = hud_name_font.render(f"SABAKI {enemy_sabaki_count}/{GAKI_SABAKI_MAX}", True, (255, 220, 240))
        screen.blit(st, (522 - st.get_width(), 99))

cutin_text_cache = {}
cutin_character_cache = {}
def get_cutin_character_image():
    # 超必殺を使った側のキャラ画像を、大きく表示できる形で用意する
    is_player = cutin_owner == "player"
    char = player_char if is_player else enemy_char
    key = (char, is_player, cutin_kind if char == "blue_suit" else "")
    if key in cutin_character_cache:
        return cutin_character_cache[key]

    if char == "blue_suit" and cutin_kind in yaju_skill_sprites:
        # ビースト化した後はアイスティーでも獣の姿のまま（戻れない）
        _kind = "beast" if cutin_kind == "ice_tea" and (yaju_beast if is_player else enemy_yaju_beast) else cutin_kind
        img = yaju_skill_sprites[_kind] if is_player else get_enemy_yaju_skill_image(_kind)
    elif char == "long_coat" and "barrage" in kmr_skill_sprites:
        img = kmr_skill_sprites["barrage"] if is_player else get_enemy_kmr_skill_image("barrage")
    elif char == "beige_coat" and "clone" in gt_skill_sprites:
        img = gt_skill_sprites["clone"] if is_player else get_enemy_gt_skill_image("clone")
    elif char == "black_jacket" and "shoulder_tackle" in komai_skill_sprites:
        img = komai_skill_sprites["shoulder_tackle"] if is_player else get_enemy_komai_skill_image("shoulder_tackle")
    elif char == "spear" and "goddess2" in kbtit_skill_sprites:
        img = kbtit_skill_sprites["goddess2"] if is_player else get_enemy_kbtit_skill_image("goddess2")
    elif char == "katana" and "super_charge" in katsuragi_skill_sprites:
        img = katsuragi_skill_sprites["super_charge"] if is_player else get_enemy_katsuragi_skill_image("super_charge")
    elif char == "blue_glasses" and "curry_fist" in shankh_skill_sprites:
        img = shankh_skill_sprites["curry_fist"]
        if not is_player:
            img = get_enemy_skill_image("curry_fist")
    elif is_player:
        img = sprites[char].get("curry", sprites[char]["idle"])
    else:
        img = get_2p_image(char, "curry" if "curry" in sprites[char] else "idle")

    # 透明な余白を切り取ってから、画面の高さいっぱい近くまで拡大する
    bbox = img.get_bounding_rect(min_alpha=8)
    if bbox.width > 0 and bbox.height > 0:
        img = img.subsurface(bbox).copy()
    target_h = 410
    target_w = max(1, int(img.get_width() * target_h / max(1, img.get_height())))
    if target_w > 430:
        target_w = 430
        target_h = max(1, int(img.get_height() * target_w / max(1, img.get_width())))
    img = pygame.transform.smoothscale(img, (target_w, target_h))
    # P1は右向き、P2は左向きにして、互いに向き合うカットインにする
    if not is_player:
        img = pygame.transform.flip(img, True, False)
    cutin_character_cache[key] = img
    return img

def draw_super_cutin():
    # 超必殺カットイン: 暗転＋使用キャラ＋斜め帯＋「カレーマシンガン」がズーム/スライドイン
    global cutin_text_cache
    if cutin_timer <= 0:
        return
    p = 1 - cutin_timer / CUTIN_FRAMES
    fade = 1.0 if cutin_timer > 8 else cutin_timer / 8
    overlay = pygame.Surface((800, 450), pygame.SRCALPHA)
    overlay.fill((5, 5, 22, int(170 * min(1.0, p * 4) * fade)))
    screen.blit(overlay, (0, 0))
    # 集中線
    for i in range(16):
        y = 60 + i * 22
        length = 90 + ((i * 67 + cutin_timer * 23) % 160)
        x = (i * 173 + cutin_timer * 31) % 900 - 50
        col = (255, 150, 30) if i % 2 else (255, 220, 120)
        pygame.draw.line(screen, col, (x, y), (x + length, y), 2)
    # 斜めの帯
    band = pygame.Surface((800, 450), pygame.SRCALPHA)
    slide = int(-180 * (1 - min(1.0, p * 2.5)) ** 2)
    pygame.draw.polygon(band, (120, 25, 0, int(215 * fade)),
                        [(-40 + slide, 268), (840 + slide, 158), (840 + slide, 262), (-40 + slide, 372)])
    pygame.draw.polygon(band, (255, 150, 25, int(255 * fade)),
                        [(-40 + slide, 268), (840 + slide, 158), (840 + slide, 170), (-40 + slide, 280)])
    pygame.draw.polygon(band, (255, 150, 25, int(255 * fade)),
                        [(-40 + slide, 360), (840 + slide, 250), (840 + slide, 262), (-40 + slide, 372)])
    screen.blit(band, (0, 0))
    # 使用キャラを大きくスライドインさせる（P1は左から、P2は右から）
    is_player = cutin_owner == "player"
    char_img = get_cutin_character_image().copy()
    char_img.set_alpha(int(255 * fade))
    ease = 1 - (1 - min(1.0, p * 2.2)) ** 3
    if is_player:
        char_x = int(-char_img.get_width() + (char_img.get_width() - 35) * ease)
    else:
        char_x = int(800 - (char_img.get_width() - 35) * ease)
    char_y = 450 - char_img.get_height() + 8
    # キャラの後ろに発光する影を置いて、背景から浮き立たせる
    glow = pygame.mask.from_surface(char_img).to_surface(
        setcolor=(255, 145, 20, 255), unsetcolor=(0, 0, 0, 0))
    glow.set_alpha(int(150 * fade))
    for dx, dy in ((-7, 0), (7, 0), (0, -7), (0, 7)):
        screen.blit(glow, (char_x + dx, char_y + dy))
    screen.blit(char_img, (char_x, char_y))
    owner_char = player_char if is_player else enemy_char
    if owner_char == "white_tshirt":
        cutin_title = "嘘つけ絶対見てたゾ！"
        title_col, edge_col = (150, 225, 255), (8, 35, 95)
    elif owner_char == "black_jacket":
        cutin_title = "ショルダータックル！"
        title_col, edge_col = (255, 170, 120), (95, 25, 10)
    elif owner_char == "beige_coat":
        cutin_title = "影分身！"
        title_col, edge_col = (205, 235, 255), (18, 32, 85)
    elif owner_char == "long_coat":
        cutin_title = "なめてんじゃねーぞ！"
        title_col, edge_col = (255, 235, 130), (110, 30, 0)
    elif owner_char == "blue_suit" and cutin_kind == "beast":
        cutin_title = "ビースト！"
        title_col, edge_col = (255, 120, 70), (110, 10, 0)
    elif owner_char == "blue_suit":
        cutin_title = "アイスティー！"
        title_col, edge_col = (255, 205, 130), (105, 55, 5)
    elif owner_char == "spear":
        cutin_title = "おじさんだと盾に！"
        title_col, edge_col = (255, 240, 180), (110, 75, 0)
    elif owner_char == "katana":
        cutin_title = "動くと当たらないだろ！？"
        title_col, edge_col = (190, 235, 255), (10, 40, 90)
    elif owner_char == "gray_hoodie":
        cutin_title = "ロケット＆マシンガン！"
        title_col, edge_col = (160, 240, 255), (10, 45, 90)
    else:
        cutin_title = "カレーマシンガン"
        title_col, edge_col = (255, 205, 60), (90, 20, 0)
    if cutin_title not in cutin_text_cache:
        base = cutin_font.render(cutin_title, True, title_col)
        edge = cutin_font.render(cutin_title, True, edge_col)
        surf = pygame.Surface((base.get_width() + 24, base.get_height() + 24), pygame.SRCALPHA)
        for dx in range(-5, 6, 2):
            for dy in range(-5, 6, 2):
                if dx or dy:
                    surf.blit(edge, (12 + dx, 12 + dy))
        surf.blit(base, (12, 12))
        if surf.get_width() > 620:
            surf = pygame.transform.smoothscale(surf, (620, int(surf.get_height() * 620 / surf.get_width())))
        cutin_text_cache[cutin_title] = surf
    title_surf = cutin_text_cache[cutin_title]
    zoom = 0.50 + 0.45 * (1 - (1 - min(1.0, p * 2.4)) ** 3)
    tw = max(1, int(title_surf.get_width() * zoom))
    th = max(1, int(title_surf.get_height() * zoom))
    text_img = pygame.transform.smoothscale(title_surf, (tw, th))
    text_img.set_alpha(int(255 * fade))
    # 技名はキャラと反対側へ寄せて、キャラの顔や体に重なりすぎないようにする
    text_center = 480 if is_player else 320
    cx = text_center + int((-260 if is_player else 260) * (1 - min(1.0, p * 2.5)) ** 2)
    screen.blit(text_img, (cx - tw // 2, 222 - th // 2))
    owner_name = char_names[player_char if is_player else enemy_char]
    sub = cutin_sub_font.render(owner_name + ("  SUPER  GIANT WATER BALL" if owner_char == "white_tshirt" else "  SUPER  SHOULDER TACKLE" if owner_char == "black_jacket" else "  SUPER  SHADOW CLONE" if owner_char == "beige_coat" else "  SUPER  FIST BARRAGE" if owner_char == "long_coat" else "  SUPER  BEAST" if owner_char == "blue_suit" and cutin_kind == "beast" else "  SUPER  ICE TEA" if owner_char == "blue_suit" else "  SUPER  ROCKET LAUNCHER + MACHINE GUN" if owner_char == "gray_hoodie" else "  SUPER  GODDESS SPEARS" if owner_char == "spear" else "  SUPER  WALL DASH" if owner_char == "katana" else "  SUPER  CURRY MACHINE GUN"),
                                True, (255, 240, 210))
    sub.set_alpha(int(255 * fade))
    screen.blit(sub, (text_center - sub.get_width() // 2, 292))

# --- キャラ技説明（MOVE LIST） ---
# キー表記は「AI戦P1 / 2P VS P1 / P2」の順（例: L/H/] はAI戦L・2P P1はH・P2は]）
COMMON_MOVES = [
    "キー表記は AI戦P1 / 2P VS P1 / P2 の順（例 L/H/]）。オンラインは両者ともAI戦P1キー",
    "AI戦P1: A/D移動 Wジャンプ Xしゃがみ Sガード J弱P K弱K Shift+J/K強 L飛び道具 U/I/O必殺 SPACE超必殺",
    "2P P1: A/D移動 Wジャンプ Xしゃがみ Sガード F弱P G弱K 左Shift+F/G強 H飛び道具 R/T/Y必殺 SPACE超必殺",
    "2P P2: J/L移動 Iジャンプ ¥しゃがみ Kガード ;弱P :弱K 右Shift+;/:強 ]飛び道具 O/P/@必殺 Enter超必殺",
    "ステップ後 前+弱P/弱K踏み込み　後+弱P対空アッパー　後+弱K足払い（下段）　ガード直後3Fはジャストガード　F3:当たり判定表示",
    "空中弱P/弱K空中技　空中しゃがみ+弱K急降下　空中ジャンプ+しゃがみ垂直落下　被弾直後と起き上がりは少し無敵　画面はドラッグで拡大縮小/F11全画面",
    "コンボはストリートファイター方式の3種類。空振りではつながらない",
    "目押しリンク: 弱パンチ/しゃがみパンチ/弱キックが当たると有利。硬直が終わる頃に次の弱技を押すとつながる（入力バッファあり）",
    "必殺キャンセル: 弱技・強パンチ・しゃがみキックなどが当たった直後に飛び道具/必殺技/超必殺を押すと硬直を中断して出る",
    "ターゲットコンボ: キャラごとの決まった順番（分岐あり）だけ硬直を中断して次が出る",
    "コンボ案内（推奨ルート・次の分岐・キャンセル締め・有利フレーム）はトレーニングモード中だけ画面下に表示される",
]
MOVE_LIST = {
    "black_jacket": ("HP300・攻撃力1.6倍。発生と硬直が遅い重戦車。技を出すと疲労が溜まり、MAXで3秒息切れスタン。", [
        "L/H/]長押し チャージアタック：溜めるほど強い。スーパーアーマー付き・ガード貫通。溜め中に被弾すると中断（アーマー付与中は中断しない）",
        "U/R/O カウンター（ゲージ1/4）：構え中に受けた技を無効化し、その技の1.5倍で返す。飛び道具も無効",
        "I/T/P コーラ（ゲージ1/3）：飲み終わると疲労全回復＋3秒間攻撃速度アップ",
        "O/Y/@ スーパーアーマー付与（ゲージ1/4）：5秒間、チャージ中を含め全ての攻撃でひるまない。飛び道具・つかみ・睡眠も無効",
        "M/B// コマファイアー（ゲージ1/3）：口から火炎放射の多段ヒット。炎で飛び道具を消す",
        "SPACE/SPACE/Enter 超必殺ショルダータックル：走る距離が長いほど強い。壁激突で0.5倍の範囲ダメージ。ジャンプで回避可",
        "強パンチ・強キックにもスーパーアーマー付き。飛び道具は持たない",
        "ターゲット【重戦車】: 弱パンチ→強パンチ／弱パンチ→弱キック→強キック／しゃがみパンチ→強キック。締めはコマファイアーキャンセル",
    ]),
    "blue_suit": ("HP240・基本スペックはShankhと同じ。通常必殺がなく、超必殺が2つある。ゲージ増加は0.65倍で溜まりが少し遅い。", [
        "L/H/] カレーバースト：カレーライスを飛ばす（ゲージ消費なし）",
        "U/R/O 超必殺ビースト（ゲージMAX）：野獣化して戻れない。HPが6割になる代わり攻撃力2倍。変身時に爆発",
        "I/T/P 超必殺アイスティー（ゲージMAX）：相手を5秒眠らせて操作不能にする。ビースト化中は使えない",
        "ターゲット【野獣】: 弱パンチ→弱キック→踏み込みキック／弱パンチ→弱パンチ→強パンチ。締めはカレーバーストキャンセル",
    ]),
    "long_coat": ("HP280・攻撃力1.35倍、発生は普通。タフで火力が高い。", [
        "L/H/] カレーバースト（ゲージ消費なし）",
        "U/R/O 稲妻（ゲージ1/5）：黒雲が相手を追って落雷。ジャンプでもしゃがみでもよけられない。ガードすれば0ダメージ",
        "I/T/P カウンター（ゲージ1/4）：構え中に受けた技を無効化し、その技の1.5倍で返す",
        "SPACE/SPACE/Enter 超必殺なめてんじゃねーぞ：ゲージ1/5から出せる（全消費、溜めた割合だけ連打が長い）。近距離必中",
        "ターゲット【落雷】: 弱キック→踏み込みパンチ／弱パンチ→弱キック→強パンチ。締めは稲妻キャンセル",
    ]),
    "white_tshirt": ("HP240・攻撃力1.2倍。発生が少し遅い代わり硬直が短くコンボがつなげやすい。強攻撃はガード貫通。ゲージ増加は0.65倍で溜まりが少し遅い。", [
        "L/H/] 便乗バースト：カレーの代わりに低火力の水玉2連撃（ゲージ消費なし）",
        "U/R/O つかみ（ゲージ1/3）：ガード中でもつかめる。つかみ中 J/F/; つかみ攻撃、K/G/: 投げ。相手はキー連打で脱出",
        "I/T/P ぶち込んでやるぜ！（ゲージ1/3）：腕から剣を生やして一振り。射程が長く、当たれば1.2秒スタン",
        "O/Y/@ おっそうだな（ゲージ1/3）：4秒間飛び道具を無効化。巨大弾も消せるがバリアは壊れる",
        "SPACE/SPACE/Enter 超必殺嘘つけ絶対見てたゾ！：巨大弾で大ダメージ。判定は低めなのでジャンプでよけられる",
        "ターゲット【便乗】: しゃがみパンチ→弱パンチ→弱キック／しゃがみパンチ→弱パンチ→強パンチ。締めは腕剣・つかみキャンセル",
    ]),
    "blue_glasses": ("HP240・バランス型。カレーとフラッグで戦う主人公格。ゲージ増加は0.9倍で少し遅い。", [
        "L/H/] カレーバースト：口からカレーライスを飛ばす（ゲージ消費なし）",
        "U/R/O パリイ（ゲージ1/5）：タイミングよく受けるとダメージ無効＋相手が大きく怯む。ゲージも増える",
        "I/T/P フラッグアタック（ゲージ1/4）：インド国旗を両手で持ってハンマーみたいに叩きつける中段。しゃがみガード不可",
        "O/Y/@ カレー拳強化（ゲージ1/4）：5秒間攻撃力1.5倍",
        "SPACE/SPACE/Enter 超必殺カレーマシンガン：ステージ全体にカレーの雨＋追尾でほぼ必中",
        "ターゲット【カレー】: 弱パンチ→弱キック→強パンチ／弱パンチ→弱キック→しゃがみキック。締めはカレー・フラッグキャンセル",
    ]),
    "beige_coat": ("HP205・攻撃速度が糞速い代わり、通常技で相手が怯まない。ゲージは20秒で自動MAX。攻撃を当てても増えるが、獲得量は0.85倍で他キャラより少し少ない。", [
        "L/H/] カレーバースト（ゲージ消費なし）",
        "U/R/O GTドリル（ゲージ1/5）：回転しながら突っ込む。18ダメージ",
        "I/T/P ドラム（ゲージ1/4）：ドラムを叩き終わるとHP5%回復",
        "O/Y/@ ドロップキック（ゲージ1/4）：両足で蹴って相手が吹っ飛んで転ぶ（ダウン。KOMAIだけ吹っ飛ばず転ばない）",
        "SPACE/SPACE/Enter 超必殺影分身：3回分の攻撃を無効化し、煙を出して相手の背後から湧く",
        "ターゲット【高速ラッシュ】: 弱パンチ→弱パンチ→弱キック／弱パンチ→弱キック→踏み込みキック。締めはGTドリルキャンセル",
    ]),
    "gray_hoodie": ("HP100・攻撃力0のネタキャラ。捌き10回成功で自動超必殺の確定勝利。捌きゲージはラウンドごとにリセット。", [
        "L/H/] カレーバースト：出るけど0ダメージ。相手の飛び道具と相殺したら捌き成功になる",
        "捌き：相手の攻撃開始から8フレーム以内に同じボタンを1つだけ押すと成功",
        "　（AI戦P1は J/K/L/U/I/O/M/SPACE、2P P1は F/G/H/R/T/Y/B/SPACE、P2は ; : ] O P @ / Enter）。ダメージ0＋相手の背後へ回る",
        "連打・同時押しでは成功しない。最初に押したボタンが判定になる",
        "10回成功で自動超必殺ロケットランチャー＆マシンガン：追尾で相手HPを全部削って確定勝利",
        "ターゲット【捌き】: 弱パンチ→弱キック（0ダメージ）。本命は捌き成功を重ねる（10回で確定勝利）",
    ]),
    "katana": ("葛城。HP240・刀1本で戦う剣士。刀モードは斬撃の射程が長く攻撃力1.05倍だが、発生・硬直が長めで攻撃速度は遅い。ゲージ増加0.8倍。立ちガードで相手の飛び道具を跳ね返せる（カレー・水玉・巨大弾）。", [
        "L/H/] 斬撃波：刀から斬撃を飛ばす（ゲージ消費なし。素手中は出せない）",
        "ガード：刀で受けると飛び道具を跳ね返す（素手中・しゃがみガードでは跳ね返せない）",
        "U/R/O 見切り（ゲージ1/5）：構え中に相手の攻撃を見切ると無効化して相手が1秒スタン。受付22F・空振り硬直22Fで、相手の攻撃モーション中に出しても見切れる",
        "I/T/P 素手（ゲージ1/3）：刀を地面に突き刺して素手で戦う。攻撃・移動が速く攻撃力1.3倍の高火力になる代わり射程が短くなり、跳ね返しと斬撃波は使えない",
        "　刀の近くでもう一度 I/T/P を押すと無料で刀を拾える（遠いと拾えない）",
        "SPACE/SPACE/Enter 超必殺「動くと当たらないだろ！？」（ゲージMAX・刀モードのみ）：SPACE長押しでチャージ→離すと前方へダッシュして壁まで行き、反対の壁から戻ってくる。往復で2回当たる。溜めるほど強い",
        "ターゲット【斬撃】: 弱パンチ→弱キック→強パンチ／弱パンチ→弱パンチ→踏み込みパンチ。締めは斬撃波・見切りキャンセル",
    ]),
    "spear": ("kbtit。HP240・槍で戦う。射程は全キャラ最長だが発生・硬直が長く攻撃頻度は低め。弱攻撃はとにかく弱く（弱パンチ4・弱キック5）、強攻撃は強い（強パンチ38・強キック44）うえ命中で相手が1.25秒スタン。ゲージ増加0.9倍。", [
        "L/H/] 槍の突き波：槍の先から突き波を飛ばす（ゲージ消費なし・間隔長め。素手中は出せない）",
        "U/R/O 槍投げ（ゲージ1/3）：槍を投げる。ガード貫通で、当たると槍が相手の足元に刺さって相手の攻撃速度が5秒低下。外れても地面に刺さる。ジャンプ・しゃがみでよけられる。投げた後は素手になる",
        "I/T/P 槍大回転（ゲージ1/2）：その場で槍を大回転させる持続多段技。近づく相手を削る（素手中は出せない）",
        "O/Y/@ 素手：槍を地面に突き刺して素手で戦う（無料）。素手は発生・硬直が速く両手に赤いオーラをまとい、弱攻撃は強め（弱パンチ9・弱キック11）だが強攻撃は控えめ（強パンチ24・強キック28）で射程はかなり短く、槍技・突き波・超必殺は出せない。刺さった槍の近くでもう一度押すと拾える",
        "黒閃：素手の通常技が当たった時3%で発生。黒い雷とともに相手の最大体力の75%を固定で削る（ガード・パリイ・捌き等で防がれたら出ない）",
        "SPACE/SPACE/Enter 超必殺「おじさんだと盾に」（ゲージMAX・槍モードのみ）：その時だけ女神みたいな姿になり、金色の槍が格子の列に沿って降り注ぎ、追尾する槍もあってほぼ必中（1本8ダメージ・ガード削り2・最大8ヒット）。持ってる赤槍も金色になる",
        "ターゲット【槍】: 弱パンチ→弱キック→強パンチ（スタン）／弱パンチ→弱パンチ→強キック。締めは槍投げ・槍大回転キャンセル",
    ]),
    "gym": ("ひでし。HP320・白い体操服。HP半分までは高耐久（被ダメージ0.65倍、ただしKOMAI・YAJUからは通常ダメージ）だが低火力0.42倍。HP半分以下で自動で怒りモード「痛いんだよおおおお！」になり、上裸体操服・腕4本に刀4本・高火力1.9倍になる代わり低耐久（被ダメージ1.35倍）。", [
        "L/H/] カレーバースト（ゲージ消費なし。怒りモードでは出せない）",
        "U/R/O やめちくりバスター（ゲージ70%消費・怒り前のみ）：必中の中火力38ダメージ。ジャンプでもしゃがみでもよけられず、ガードしても12ダメージ",
        "怒りモードでは必殺技が消える（超必殺もなし）。通常技だけだが4本刀で高火力",
        "ターゲット【体操】: 弱パンチ→弱キック→強パンチ／弱パンチ→弱パンチ→強キック。締めはやめちくりバスターキャンセル（怒り前）",
    ]),
}
def draw_move_list():
    draw_stage_background()
    overlay = pygame.Surface((800, 450), pygame.SRCALPHA)
    overlay.fill((5, 8, 24, 228))
    screen.blit(overlay, (0, 0))
    title = glow_text("MOVE LIST", move_title_font, (255, 255, 255))
    screen.blit(title, ((800 - title.get_width()) // 2, 8))
    draw_mouse_back_button()
    char = characters[move_list_select]
    # キャラ切り替えタブ
    for i, c in enumerate(characters):
        x = 6 + i * 79
        selected = i == move_list_select
        t = char_name_font.render(char_names[c], True, (255, 220, 0) if selected else (220, 230, 245))
        if t.get_width() > 84:  # GAKInoShankh など長い名前はタブ幅に収める
            t = pygame.transform.smoothscale(t, (84, max(1, int(t.get_height() * 84 / t.get_width()))))
        pos = (x + 38 - t.get_width() // 2, 56)
        if selected:
            draw_selection_bar(t, pos, 77, 30, center_x=x + 38)
        screen.blit(t, pos)
    # 左にキャラ絵（P2カラーも並べる）
    img = pygame.transform.smoothscale(sprites[char]["idle"], (150, 131))
    screen.blit(img, (18, 92))
    img2 = pygame.transform.flip(pygame.transform.smoothscale(get_2p_image(char, "idle"), (110, 96)), True, False)
    screen.blit(img2, (58, 218))
    p1t = move_small_font.render("P1", True, (120, 190, 255))
    screen.blit(p1t, (78, 88))
    p2t = move_small_font.render("P2", True, (255, 130, 130))
    screen.blit(p2t, (104, 214))
    name = move_name_font.render(char_names[char], True, (255, 230, 120))
    screen.blit(name, (186, 86))
    desc, moves = MOVE_LIST[char]
    wrapped = []
    for idx, line in enumerate([desc] + moves):
        col = (170, 225, 255) if idx == 0 else (240, 246, 255)
        while line:
            cut = len(line)
            while cut > 1 and move_body_font.size(line[:cut])[0] > 578:
                cut -= 1
            wrapped.append((line[:cut], col))
            line = line[cut:]
    global move_list_scroll
    visible = 8
    move_list_scroll = max(0, min(move_list_scroll, max(0, len(wrapped) - visible)))
    y = 118
    for text, col in wrapped[move_list_scroll:move_list_scroll + visible]:
        t = move_body_font.render(text, True, col)
        screen.blit(t, (186, y))
        y += 25
    if len(wrapped) > visible:
        ind = move_small_font.render(f"W/S・↑/↓ スクロール {move_list_scroll + 1}-{min(len(wrapped), move_list_scroll + visible)}/{len(wrapped)}", True, (255, 220, 120))
        screen.blit(ind, (782 - ind.get_width(), 306))
    # 共通操作（下部）
    pygame.draw.line(screen, (90, 140, 220), (18, 330), (782, 330), 2)
    cy = 330
    for line in COMMON_MOVES:
        t = move_small_font.render(line, True, (255, 240, 190))
        screen.blit(t, (24, cy))
        cy += 16
    guide = move_small_font.render("A/D・J/L・←/→ / タブクリック: キャラ切替　W/S・I/K・↑/↓ / ホイール: スクロール　G・:・Tab・Esc / 右クリック: 戻る　F11: フルスクリーン" if two_player else "A/D・←/→ / タブクリック: キャラ切替　W/S・↑/↓ / ホイール: スクロール　K・J・Enter・Esc / 右クリック: 戻る　F11: フルスクリーン", True, (205, 248, 255))
    blit_centered_fit(guide, 428)
    present_frame()

def draw_title():
    if title_bg_img is not None:
        screen.blit(title_bg_img, (0, 0))
    else:
        draw_stage_background()
    overlay = pygame.Surface((800, 450), pygame.SRCALPHA)
    overlay.fill((8, 12, 34, 95))
    screen.blit(overlay, (0, 0))
    if title_logo_img is not None:
        screen.blit(title_logo_img, ((800-title_logo_img.get_width())//2, 8))
    else:
        draw_outlined_text("Straight", logo_font, (255, 235, 120), (90, 35, 0), (400, 145), 5)
        draw_outlined_text("Fighter", logo_font, (255, 110, 45), (70, 10, 25), (400, 215), 5)
        sub = small_font.render("※They are gay", True, (190, 225, 255))
        screen.blit(sub, ((800 - sub.get_width()) // 2, 278))
    # 左右下の空きスペースに写真カードを置く（ロゴとスタート文字には重ねない）
    if title_left_img is not None:
        screen.blit(title_left_img, (4, 202))
    if title_right_img is not None:
        screen.blit(title_right_img, (800 - title_right_img.get_width() - 4, 202))
    if (pygame.time.get_ticks() // 550) % 2 == 0:
        draw_outlined_text("J / ENTER / クリック でスタート", font, (255, 255, 255), (0, 0, 0), (400, 348), 3)
    _fs = move_small_font.render("F11: フルスクリーン　F3: 当たり判定表示", True, (205, 240, 255))
    screen.blit(_fs, ((800 - _fs.get_width()) // 2, 420))
    _ver = move_small_font.render("Ver. " + GAME_VERSION, True, (190, 225, 255))
    screen.blit(_ver, (800 - _ver.get_width() - 10, 420))
    # 技の説明はトレーニングモードでのみ表示する
    present_frame()

def draw_select():
    draw_stage_background()
    overlay = pygame.Surface((800,450), pygame.SRCALPHA)
    overlay.fill((0,0,0,140 if select_step == 3 else 175))
    screen.blit(overlay,(0,0))
    if select_step == 0:
        title_text = "MODE SELECT"
    elif select_step == 3:
        title_text = "STAGE SELECT"
    else:
        title_text = "CHARACTER SELECT"
    head_font = mode_title_font if select_step==0 else (stage_title_font if select_step==3 else char_title_font)
    title=glow_text(title_text,head_font,(255,255,255))
    screen.blit(title,((800-title.get_width())//2,14))
    draw_mouse_back_button("← タイトル" if select_step == 0 else "← 戻る")
    if select_step==0:
        for i,name in enumerate(mode_list):
            y=62+i*27
            col=(255,220,0) if i==mode_select else (255,255,255)
            t=glow_text(name,mode_font,col,(255,180,0) if i==mode_select else (0,120,200))
            pos=((800-t.get_width())//2,y)
            if i==mode_select:
                draw_selection_bar(t, pos, 320, 27)
            screen.blit(t,pos)
        g=guide_font.render("A/D・W/S or ARROWS / MOUSE: SELECT   J / ENTER / CLICK: OK   RIGHT-CLICK: TITLE",True,(205,248,255))
        if online_status:
            st=move_small_font.render(online_status,True,(255,220,120))
            blit_centered_fit(st,364)
        blit_centered_fit(g,388)
        g2=move_small_font.render("ARCADE: 1本勝負の連戦（全9人制覇でクリア・HP全回復・ゲージ持ち越し）　キャラ選択でL/H/R: ランダム",True,(255,240,190))
        blit_centered_fit(g2,414)
        present_frame()
        return
    if select_step==3:
        prev_index = (stage_select - 1) % len(stages)
        next_index = (stage_select + 1) % len(stages)
        draw_stage_preview(prev_index, 25, 160, 160, 90)
        draw_stage_preview(next_index, 615, 160, 160, 90)
        dim = pygame.Surface((160,90), pygame.SRCALPHA)
        dim.fill((0,0,0,120))
        screen.blit(dim,(25,160))
        screen.blit(dim,(615,160))
        draw_stage_preview(stage_select, 200, 95, 400, 225)
        pygame.draw.rect(screen,(255,220,0),(200,95,400,225),4)
        stage_text=stage_font.render("<  " + stages[stage_select][1] + "  >",True,(255,255,255))
        screen.blit(stage_text,((800-stage_text.get_width())//2,322))
        count_text=guide_font.render(str(stage_select + 1) + " / " + str(len(stages)),True,(205,248,255))
        screen.blit(count_text,((800-count_text.get_width())//2,384))
        g=guide_font.render(("ONLINE: P1がステージ選択中… Esc: 切断" if online_player == 2 else "ONLINE STAGE:  A/D / SIDE CLICK / WHEEL: SELECT   L / MIDDLE-CLICK: RANDOM   J / ENTER / CENTER CLICK: FIGHT!   Esc: 切断") if online else "STAGE:  A/D or LEFT/RIGHT / SIDE CLICK / WHEEL: SELECT   L / MIDDLE-CLICK: RANDOM   J / ENTER / CENTER CLICK: FIGHT!   K / RIGHT-CLICK: BACK" if not two_player else "STAGE:  A/D・J/L / SIDE CLICK / WHEEL: SELECT   H/] / MIDDLE-CLICK: RANDOM   F/; / CENTER CLICK: FIGHT!   G/: / RIGHT-CLICK: BACK",True,(205,248,255))
        blit_centered_fit(g,414)
        present_frame()
        return
    for i,char in enumerate(characters):
        x=4+i*79
        base = get_2p_image(char,"idle") if i==enemy_select else sprites[char]["idle"]
        img=pygame.transform.smoothscale(base,(76,67))
        if i==enemy_select:
            img=pygame.transform.flip(img,True,False)
        screen.blit(img,(x,150))
        name=glow_text(char_names[char],char_name_font,(255,255,255))
        if name.get_width() > 90:  # GAKInoShankh など長い名前は枠幅に収める
            name = pygame.transform.smoothscale(name, (90, max(1, int(name.get_height() * 90 / name.get_width()))))
        screen.blit(name,(x+38-name.get_width()//2,240))
        if i==player_select:
            pygame.draw.rect(screen,(255,220,0),(x-2,146,80,92),4)
            t=small_font.render("P1",True,(255,220,0)); screen.blit(t,(x+38-t.get_width()//2,120))
        if i==enemy_select:
            pygame.draw.rect(screen,(255,60,60),(x-2,146,80,92),3)
            t=small_font.render("P2",True,(255,60,60)); screen.blit(t,(x+38-t.get_width()//2,268))
    stage_text=stage_font.render("ステージ: " + stages[stage_select][1],True,(255,255,255))
    screen.blit(stage_text,((800-stage_text.get_width())//2,300))
    if select_step==1 and online:
        guide=f"ONLINE あなたはP{online_player}:  A/D / MOUSE: SELECT   J / ENTER / CLICK: OK   R: RANDOM   Esc: 切断"
    elif select_step==1:
        guide="P1:  A/D / MOUSE: SELECT   F / CLICK: OK   H: RANDOM   G / RIGHT-CLICK: BACK   Tab: MOVE LIST" if two_player else "P1:  A/D / MOUSE: SELECT   J / CLICK: OK   L: RANDOM   K / RIGHT-CLICK: BACK   H: MOVE LIST"
    elif two_player:
        guide="P2:  J / L / MOUSE: SELECT   ; / CLICK: OK   : / RIGHT-CLICK: BACK   ] / MIDDLE-CLICK: RANDOM   Tab: MOVE LIST"
    else:
        guide="P2(CPU):  A/D or LEFT/RIGHT / MOUSE: SELECT   J / ENTER / CLICK: OK   K / RIGHT-CLICK: BACK   L / MIDDLE-CLICK: RANDOM   H: MOVE LIST"
    g=guide_font.render(guide,True,(205,248,255))
    blit_centered_fit(g,365)
    if online and select_step == 1:
        _msg = ("決定済み！相手を待っています…" if online_local_confirmed and not online_remote_confirmed else
                "相手は決定済み。キャラを選んでね" if online_remote_confirmed and not online_local_confirmed else "")
        if _msg:
            _t = small_font.render(_msg, True, (255, 220, 120))
            screen.blit(_t, ((800 - _t.get_width()) // 2, 392))
    present_frame()

# --- マウス操作（メニュー選択用） ---
# ホバーで選択を合わせ、左クリックで決定・右クリックで戻る・ホイールで切り替え。
# 決定/戻るは既存のキー処理へ合成キーイベントを送って再利用するので、
# AI戦（J/K）と2P VS（F/G・;/:）のキー配置の違いもそのまま効く。
def _mouse_post_key(key, unicode=""):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=key, unicode=unicode, mod=0))
def _mouse_mode_rect(i):
    return pygame.Rect(240, 60 + i * 27, 320, 27)
def _mouse_pause_rect(i):
    return pygame.Rect(210, 102 + i * 42, 380, 42)
def _mouse_char_rect(i):
    return pygame.Rect(2 + i * 79, 116, 79, 172)
def _mouse_tab_rect(i):
    return pygame.Rect(4 + i * 79, 46, 77, 40)
def _mouse_confirm():
    # 現在の画面の「決定」キーを送る
    if online:
        _mouse_post_key(pygame.K_j, "j")
    elif paused:
        _mouse_post_key(pygame.K_f if two_player else pygame.K_j, "f" if two_player else "j")
    elif select_mode and select_step == 2 and two_player:
        _mouse_post_key(P2_KEY_PUNCH, ";")
    elif select_mode and two_player:
        _mouse_post_key(pygame.K_f, "f")
    else:
        _mouse_post_key(pygame.K_j, "j")
def _mouse_back():
    # 現在の画面の「戻る」。モード選択からはタイトルへ
    global title_mode
    if online_waiting:
        online_send({"type": "bye"})
        online_disconnect("キャンセルしました", to_setup=True)
    elif online and select_mode:
        online_send({"type": "bye"})
        online_disconnect("切断しました")
    elif move_list_mode or paused:
        _mouse_post_key(pygame.K_ESCAPE)
    elif select_mode and select_step == 0:
        title_mode = True
    elif select_mode and select_step == 2 and two_player:
        _mouse_post_key(P2_KEY_KICK, ":")
    elif select_mode:
        _mouse_post_key(pygame.K_g if two_player else pygame.K_k, "g" if two_player else "k")
def handle_mouse_motion(pos):
    global mode_select, player_select, enemy_select, pause_select
    if move_list_mode or title_mode or online_setup_mode or online_waiting:
        return
    if paused:
        for i in range(len(pause_options)):
            if _mouse_pause_rect(i).collidepoint(pos):
                pause_select = i
                return
    elif select_mode and select_step == 0:
        for i in range(len(mode_list)):
            if _mouse_mode_rect(i).collidepoint(pos):
                mode_select = i
                return
    elif select_mode and select_step in (1, 2):
        for i in range(len(characters)):
            if _mouse_char_rect(i).collidepoint(pos):
                if online and select_step == 1:
                    if not online_local_confirmed and online_own_select_index() != i:
                        online_set_own_select(i)
                        online_send({"type": "cursor", "index": i})
                elif select_step == 1:
                    player_select = i
                else:
                    enemy_select = i
                return
def handle_mouse_wheel(dy):
    # dy>0: ホイール上（前へ） / dy<0: ホイール下（次へ）
    global mode_select, player_select, enemy_select, stage_select, pause_select, move_list_scroll
    if match_end_input_locked():
        return
    if dy == 0:
        return
    step = -1 if dy > 0 else 1
    if move_list_mode:
        move_list_scroll = max(0, move_list_scroll + step)
    elif paused:
        pause_select = (pause_select + step) % len(pause_options)
    elif select_mode and select_step == 0:
        mode_select = (mode_select + step) % len(mode_list)
    elif select_mode and select_step == 1 and online:
        if not online_local_confirmed:
            online_send({"type": "cursor", "index": online_set_own_select(online_own_select_index() + step)})
    elif select_mode and select_step == 1:
        player_select = (player_select + step) % len(characters)
    elif select_mode and select_step == 2:
        enemy_select = (enemy_select + step) % len(characters)
    elif select_mode and select_step == 3 and online:
        if online_player == 1:
            stage_select = (stage_select + step) % len(stages)
            online_send({"type": "stage_cursor", "index": stage_select})
    elif select_mode and select_step == 3:
        stage_select = (stage_select + step) % len(stages)
def handle_mouse_click(pos, button):
    global mode_select, player_select, enemy_select, stage_select, pause_select
    global move_list_select, move_list_scroll, request_rematch
    global online_setup_field, online_role, online_local_rematch_queued
    if match_end_input_locked():
        return
    if button == 4:   # 旧式ホイール上
        handle_mouse_wheel(1)
        return
    if button == 5:   # 旧式ホイール下
        handle_mouse_wheel(-1)
        return
    if button == 3:   # 右クリック: 戻る
        if move_list_mode or paused or select_mode:
            _mouse_back()
        return
    if button == 2:   # 中クリック: ランダム（キャラP2選択・ステージ選択）
        if online and select_mode and not move_list_mode and select_step == 1:
            if not online_local_confirmed:
                online_set_own_select(random.randrange(len(characters)))
                online_confirm_char()
        elif online and select_mode and not move_list_mode and select_step == 3:
            if online_player == 1:
                stage_select = random.randrange(len(stages))
                online_send({"type": "stage_cursor", "index": stage_select})
        elif select_mode and not move_list_mode and select_step == 2:
            enemy_select = random.randrange(len(characters))
            _mouse_confirm()
        elif select_mode and not move_list_mode and select_step == 3:
            stage_select = random.randrange(len(stages))
        elif select_mode and not move_list_mode and select_step == 1:
            player_select = random.randrange(len(characters))
        return
    if button != 1:
        return
    # 左クリック
    if online_setup_mode:
        if MOUSE_BACK_RECT.collidepoint(pos):
            online_setup_mode_off()
            return
        for i, rect in enumerate(ONLINE_FIELD_RECTS):
            if rect.collidepoint(pos):
                if i == 4:
                    online_setup_field = 4
                    online_connect()
                elif i == 0:
                    online_setup_field = 0
                    online_role = "join" if online_role == "host" else "host"
                elif not (i == 1 and online_role == "host"):
                    online_setup_field = i
                return
        return
    if online_waiting:
        if MOUSE_BACK_RECT.collidepoint(pos):
            _mouse_back()
        return
    if move_list_mode:
        if MOUSE_BACK_RECT.collidepoint(pos):
            _mouse_back()
            return
        for i in range(len(characters)):
            if _mouse_tab_rect(i).collidepoint(pos):
                move_list_select = i
                move_list_scroll = 0
                return
        return
    if title_mode:
        _mouse_confirm()
        return
    if paused:
        if MOUSE_BACK_RECT.collidepoint(pos):
            _mouse_back()
            return
        for i in range(len(pause_options)):
            if _mouse_pause_rect(i).collidepoint(pos):
                pause_select = i
                _mouse_confirm()
                return
        return
    if select_mode:
        if MOUSE_BACK_RECT.collidepoint(pos):
            _mouse_back()
            return
        if select_step == 0:
            for i in range(len(mode_list)):
                if _mouse_mode_rect(i).collidepoint(pos):
                    mode_select = i
                    _mouse_confirm()
                    return
        elif select_step in (1, 2):
            for i in range(len(characters)):
                if _mouse_char_rect(i).collidepoint(pos):
                    if online and select_step == 1:
                        if not online_local_confirmed:
                            online_set_own_select(i)
                            online_confirm_char()
                    elif select_step == 1:
                        player_select = i
                        _mouse_confirm()
                    else:
                        enemy_select = i
                        _mouse_confirm()
                    return
        elif select_step == 3:
            if online and online_player == 2:
                return
            if pygame.Rect(25, 160, 160, 90).collidepoint(pos) or pygame.Rect(140, 312, 90, 54).collidepoint(pos):
                stage_select = (stage_select - 1) % len(stages)
                if online:
                    online_send({"type": "stage_cursor", "index": stage_select})
            elif pygame.Rect(615, 160, 160, 90).collidepoint(pos) or pygame.Rect(570, 312, 90, 54).collidepoint(pos):
                stage_select = (stage_select + 1) % len(stages)
                if online:
                    online_send({"type": "stage_cursor", "index": stage_select})
            elif pygame.Rect(200, 95, 400, 225).collidepoint(pos) or pygame.Rect(230, 312, 340, 54).collidepoint(pos):
                _mouse_confirm()
        return
    if game_over and not training:
        # ラウンド終了のスキップ／試合終了後の次戦（Nキーと同じ）
        if online:
            online_local_rematch_queued = True
        else:
            request_rematch = True

while running:
    online_poll()
    online_auto_update()
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False
        if event.type in (pygame.KEYDOWN, pygame.KEYUP):
            _sym = getattr(event, "unicode", "")
            if _sym == "\\":
                _sym = "¥"   # ¥キーは環境によってバックスラッシュとして届く
            if _sym not in (";", ":", "]", "@", "¥", "/"):
                _sym = P2_SYMBOL_KEYS.get(event.key, "")
            if _sym:
                if event.type == pygame.KEYDOWN:
                    p2_symbol_held.add(_sym)
                else:
                    p2_symbol_held.discard(_sym)
        # 日本語キーボードでも ; : ] @ ¥ / を同じキーとして扱う
        event_key = P2_SYMBOL_TO_KEY.get(_sym, event.key) if event.type in (pygame.KEYDOWN, pygame.KEYUP) else None
        if event.type == pygame.VIDEORESIZE and not fullscreen:
            # ウィンドウをドラッグで小さく/大きくしても、論理画面はそのまま拡大縮小表示
            window_size = (max(320, event.w), max(180, event.h))
            window = pygame.display.set_mode(window_size, pygame.RESIZABLE)
        if event.type == pygame.KEYDOWN and event_key == pygame.K_F3:
            show_hitboxes = not show_hitboxes
            continue
        if event.type == pygame.KEYDOWN and match_end_input_locked():
            continue
        if event.type == pygame.KEYDOWN and event_key == pygame.K_F11:
            # F11でフルスクリーン切り替え（縦横比を保って画面いっぱいに拡大）
            fullscreen = not fullscreen
            try:
                if fullscreen:
                    window = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
                else:
                    window = pygame.display.set_mode(window_size, pygame.RESIZABLE)
            except pygame.error:
                fullscreen = False
                window = pygame.display.set_mode(window_size, pygame.RESIZABLE)
            continue
        if event.type == pygame.MOUSEMOTION:
            handle_mouse_motion(to_logical_pos(event.pos))
        elif event.type == pygame.MOUSEBUTTONDOWN:
            handle_mouse_click(to_logical_pos(event.pos), event.button)
        elif event.type == getattr(pygame, "MOUSEWHEEL", -1):
            handle_mouse_wheel(event.y)
        if online_setup_mode and event.type == pygame.TEXTINPUT:
            _text = "".join(c for c in event.text if 33 <= ord(c) <= 126)
            if online_setup_field == 1 and online_role == "join":
                online_host_text = (online_host_text + _text)[:64]
            elif online_setup_field == 2:
                online_port_text = (online_port_text + "".join(c for c in _text if c.isdigit()))[:5]
            elif online_setup_field == 3:
                online_room_text = (online_room_text + _text.upper())[:32]
        elif online_setup_mode and event.type == pygame.KEYDOWN:
            if event_key == pygame.K_ESCAPE:
                online_setup_mode_off()
            elif event_key in (pygame.K_TAB, pygame.K_DOWN):
                online_setup_next_field(1)
            elif event_key == pygame.K_UP:
                online_setup_next_field(-1)
            elif online_setup_field == 0 and event_key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_a, pygame.K_d):
                online_role = "join" if online_role == "host" else "host"
            elif event_key == pygame.K_BACKSPACE:
                if online_setup_field == 1 and online_role == "join":
                    online_host_text = online_host_text[:-1]
                elif online_setup_field == 2:
                    online_port_text = online_port_text[:-1]
                elif online_setup_field == 3:
                    online_room_text = online_room_text[:-1]
            elif event_key == pygame.K_DELETE:
                if online_setup_field == 1 and online_role == "join":
                    online_host_text = ""
                elif online_setup_field == 2:
                    online_port_text = ""
                elif online_setup_field == 3:
                    online_room_text = ""
            elif event_key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                online_connect()
        elif online_waiting and event.type == pygame.KEYDOWN and event_key == pygame.K_ESCAPE:
            online_send({"type": "bye"})
            online_disconnect("キャンセルしました", to_setup=True)
        elif move_list_mode and event.type == pygame.KEYDOWN:
            # 技説明の操作もモードに合わせる（AI戦・トレーニングは前のキー、2P VSは新キー）
            if event_key in ((pygame.K_a, pygame.K_j, pygame.K_LEFT) if two_player else (pygame.K_a, pygame.K_LEFT)):
                move_list_select = (move_list_select - 1) % len(characters)
                move_list_scroll = 0
            elif event_key in ((pygame.K_d, pygame.K_l, pygame.K_RIGHT) if two_player else (pygame.K_d, pygame.K_RIGHT)):
                move_list_select = (move_list_select + 1) % len(characters)
                move_list_scroll = 0
            elif event_key in ((pygame.K_w, pygame.K_i, pygame.K_UP) if two_player else (pygame.K_w, pygame.K_UP)):
                move_list_scroll = max(0, move_list_scroll - 1)
            elif event_key in ((pygame.K_s, pygame.K_k, pygame.K_DOWN) if two_player else (pygame.K_s, pygame.K_DOWN)):
                move_list_scroll = move_list_scroll + 1
            elif event_key in ((pygame.K_g, P2_KEY_KICK, pygame.K_ESCAPE, pygame.K_TAB, pygame.K_BACKSPACE) if two_player else (pygame.K_k, pygame.K_j, pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_ESCAPE, pygame.K_BACKSPACE)):
                move_list_mode = False
                if move_list_return == "pause":
                    paused = True
        elif title_mode and event.type == pygame.KEYDOWN and event_key in (pygame.K_j, pygame.K_RETURN, pygame.K_KP_ENTER):
            title_mode = False
            select_mode = True
            select_step = 0
        elif select_mode and event.type == pygame.KEYDOWN:
            if select_step == 0:
                if event_key in (pygame.K_a, pygame.K_LEFT, pygame.K_w, pygame.K_UP):
                    mode_select = (mode_select-1) % len(mode_list)
                elif event_key in (pygame.K_d, pygame.K_RIGHT, pygame.K_s, pygame.K_DOWN):
                    mode_select = (mode_select+1) % len(mode_list)
                elif event_key in (pygame.K_j, pygame.K_RETURN, pygame.K_KP_ENTER):
                    if mode_list[mode_select] == "MOVE LIST":
                        move_list_mode = True
                        move_list_scroll = 0
                        move_list_return = "mode"
                        move_list_select = player_select
                    elif mode_list[mode_select] == "ONLINE":
                        online_setup_mode = True
                        online_setup_field = 0
                        online_status = ""
                    elif mode_list[mode_select] == "2P VS":
                        two_player = True
                        training = False
                        arcade = False
                        select_step = 1
                    elif mode_list[mode_select] == "TRAINING":
                        two_player = False
                        training = True
                        arcade = False
                        select_step = 1
                    elif mode_list[mode_select] == "ARCADE":
                        two_player = False
                        training = False
                        arcade = True
                        arcade_streak = 0
                        arcade_defeated = set()
                        arcade_clear = False
                        arcade_gameover = False
                        select_step = 1
                    else:
                        two_player = False
                        training = False
                        arcade = False
                        difficulty = mode_list[mode_select]
                        select_step = 1
            elif select_step == 1:
                if online:
                    if event_key == pygame.K_ESCAPE:
                        online_send({"type": "bye"})
                        online_disconnect("切断しました")
                    elif not online_local_confirmed and event_key in (pygame.K_a, pygame.K_LEFT):
                        online_send({"type": "cursor", "index": online_set_own_select(online_own_select_index() - 1)})
                    elif not online_local_confirmed and event_key in (pygame.K_d, pygame.K_RIGHT):
                        online_send({"type": "cursor", "index": online_set_own_select(online_own_select_index() + 1)})
                    elif not online_local_confirmed and event_key == pygame.K_r:
                        online_send({"type": "cursor", "index": online_set_own_select(random.randrange(len(characters)))})
                        online_confirm_char()
                    elif event_key in (pygame.K_j, pygame.K_RETURN, pygame.K_KP_ENTER):
                        online_confirm_char()
                # AI戦・トレーニングは前のキー（J決定 K戻る H技説明）、2P VSだけ新キー（F決定 G戻る Tab技説明）
                elif event_key == (pygame.K_TAB if two_player else pygame.K_h):
                    move_list_mode = True
                    move_list_scroll = 0
                    move_list_return = "select"
                    move_list_select = player_select
                elif event_key in (pygame.K_a, pygame.K_LEFT) and not (two_player and event_key == pygame.K_LEFT):
                    player_select = (player_select-1) % len(characters)
                elif event_key in (pygame.K_d, pygame.K_RIGHT) and not (two_player and event_key == pygame.K_RIGHT):
                    player_select = (player_select+1) % len(characters)
                elif event_key == (pygame.K_h if two_player else pygame.K_l):
                    # P1ランダム選択（AI戦L / 2P VSはH）: ランダムに決めて次へ
                    player_select = random.randrange(len(characters))
                    player_char = characters[player_select]
                    if arcade:
                        _pool = [c for c in characters if c != player_char]
                        enemy_char = random.choice(_pool)
                        enemy_select = characters.index(enemy_char)
                        select_step = 3
                    else:
                        select_step = 2
                elif event_key in ((pygame.K_f, pygame.K_RETURN) if two_player else (pygame.K_j, pygame.K_RETURN)):
                    player_char = characters[player_select]
                    if arcade:
                        _pool = [c for c in characters if c != player_char]
                        enemy_char = random.choice(_pool)
                        enemy_select = characters.index(enemy_char)
                        select_step = 3
                    else:
                        select_step = 2
                elif event_key in ((pygame.K_g, pygame.K_BACKSPACE, pygame.K_ESCAPE) if two_player else (pygame.K_k, pygame.K_BACKSPACE, pygame.K_ESCAPE)):
                    select_step = 0
            elif select_step == 2:
                if event_key == (pygame.K_TAB if two_player else pygame.K_h):
                    move_list_mode = True
                    move_list_scroll = 0
                    move_list_return = "select"
                    move_list_select = enemy_select
                elif two_player:
                    # P2本人が選ぶ: J/Lで選択、;で決定、:で戻る、]でランダム
                    if event_key in (pygame.K_j, pygame.K_LEFT):
                        enemy_select = (enemy_select-1) % len(characters)
                    elif event_key in (pygame.K_l, pygame.K_RIGHT):
                        enemy_select = (enemy_select+1) % len(characters)
                    elif event_key == P2_KEY_PROJECTILE:
                        enemy_select = random.randrange(len(characters))
                        enemy_char = characters[enemy_select]
                        select_step = 3
                    elif event_key in (P2_KEY_PUNCH, pygame.K_RETURN, pygame.K_KP_ENTER):
                        enemy_char = characters[enemy_select]
                        select_step = 3
                    elif event_key in (P2_KEY_KICK, pygame.K_BACKSPACE):
                        select_step = 1
                elif event_key in (pygame.K_a, pygame.K_LEFT):
                    enemy_select = (enemy_select-1) % len(characters)
                elif event_key in (pygame.K_d, pygame.K_RIGHT):
                    enemy_select = (enemy_select+1) % len(characters)
                elif event_key == pygame.K_l:
                    enemy_select = random.randrange(len(characters))
                    enemy_char = characters[enemy_select]
                    select_step = 3
                elif event_key in (pygame.K_j, pygame.K_RETURN):
                    enemy_char = characters[enemy_select]
                    select_step = 3
                elif event_key in (pygame.K_k, pygame.K_BACKSPACE, pygame.K_ESCAPE):
                    select_step = 1
            else:
                if online:
                    if event_key == pygame.K_ESCAPE:
                        online_send({"type": "bye"})
                        online_disconnect("切断しました")
                    elif online_player == 1 and event_key in (pygame.K_a, pygame.K_LEFT):
                        stage_select = (stage_select-1) % len(stages)
                        online_send({"type": "stage_cursor", "index": stage_select})
                    elif online_player == 1 and event_key in (pygame.K_d, pygame.K_RIGHT):
                        stage_select = (stage_select+1) % len(stages)
                        online_send({"type": "stage_cursor", "index": stage_select})
                    elif online_player == 1 and event_key == pygame.K_l:
                        stage_select = random.randrange(len(stages))
                        online_send({"type": "stage_cursor", "index": stage_select})
                    elif online_player == 1 and event_key in (pygame.K_j, pygame.K_RETURN, pygame.K_KP_ENTER):
                        online_host_start_match()
                elif event_key in (pygame.K_a, pygame.K_LEFT) or (two_player and event_key == pygame.K_j):
                    stage_select = (stage_select-1) % len(stages)
                elif event_key in (pygame.K_d, pygame.K_RIGHT) or (two_player and event_key == pygame.K_l):
                    stage_select = (stage_select+1) % len(stages)
                elif event_key == (pygame.K_h if two_player else pygame.K_l) or (two_player and event_key == P2_KEY_PROJECTILE):
                    stage_select = random.randrange(len(stages))
                elif event_key in ((pygame.K_g, pygame.K_BACKSPACE, pygame.K_ESCAPE) if two_player else (pygame.K_k, pygame.K_BACKSPACE, pygame.K_ESCAPE)) or (two_player and event_key == P2_KEY_KICK):
                    select_step = 2
                elif event_key in ((pygame.K_f, pygame.K_RETURN, pygame.K_KP_ENTER) if two_player else (pygame.K_j, pygame.K_RETURN, pygame.K_KP_ENTER)) or (two_player and event_key == P2_KEY_PUNCH):
                    player_char = characters[player_select]
                    enemy_char = characters[enemy_select]
                    reset_match()
                    select_mode = False
        elif event.type == pygame.KEYDOWN and paused:
            if event_key in ((pygame.K_a, pygame.K_j, pygame.K_LEFT, pygame.K_w, pygame.K_i, pygame.K_UP) if two_player else (pygame.K_a, pygame.K_LEFT, pygame.K_w, pygame.K_UP)):
                pause_select = (pause_select-1) % len(pause_options)
            elif event_key in ((pygame.K_d, pygame.K_l, pygame.K_RIGHT, pygame.K_s, pygame.K_k, pygame.K_DOWN) if two_player else (pygame.K_d, pygame.K_RIGHT, pygame.K_s, pygame.K_DOWN)):
                pause_select = (pause_select+1) % len(pause_options)
            elif event_key in ((pygame.K_g, P2_KEY_KICK, pygame.K_ESCAPE) if two_player else (pygame.K_k, pygame.K_ESCAPE)):
                paused = False
            elif event_key in ((pygame.K_f, P2_KEY_PUNCH, pygame.K_RETURN, pygame.K_KP_ENTER) if two_player else (pygame.K_j, pygame.K_RETURN, pygame.K_KP_ENTER)):
                if pause_select == 0:
                    paused = False
                elif pause_select == 1:
                    paused = False
                    move_list_mode = True
                    move_list_scroll = 0
                    move_list_return = "pause"
                    move_list_select = characters.index(player_char)
                elif pause_select == 2:
                    show_hitboxes = not show_hitboxes
                elif pause_select == 3:
                    go_main_menu(0)
                elif pause_select == 4:
                    go_main_menu(1)
                else:
                    paused = False
                    title_mode = True
                    select_mode = True
                    select_step = 0
        elif event.type == pygame.KEYDOWN and online and event_key == pygame.K_ESCAPE and not select_mode:
            online_send({"type": "bye"})
            online_disconnect("切断しました")
        elif event.type == pygame.KEYDOWN and (event_key == pygame.K_ESCAPE or (not two_player and event_key == pygame.K_p)):
            paused = True
            pause_select = 0
            pause_snapshot = screen.copy()
        elif event.type == pygame.KEYDOWN and game_over and not training and not online:
            # ラウンド終了時はメニューを出さない。次ラウンドへ進むだけ
            # (メインメニューはEscのポーズからだけ。PはP2のI必殺)
            if player_wins >= wins_needed() or enemy_wins >= wins_needed():
                # 試合終了後はNキーだけが次戦開始（2P対戦ではP2のEnter/;でも可）
                if event_key == pygame.K_n or (two_player and event_key in (pygame.K_RETURN, pygame.K_KP_ENTER, P2_KEY_PUNCH)):
                    request_rematch = True
            elif event_key in ((pygame.K_f, P2_KEY_PUNCH, pygame.K_RETURN, pygame.K_KP_ENTER) if two_player else (pygame.K_j, pygame.K_r, pygame.K_RETURN, pygame.K_KP_ENTER)):
                request_rematch = True
    if match_end_lock_timer > 0:
        match_end_lock_timer = match_end_lock_timer - 1
    pygame.mouse.set_visible(move_list_mode or title_mode or select_mode or paused or game_over or online_setup_mode or online_waiting)
    if online_setup_mode:
        draw_online_setup()
        clock.tick(60)
        continue
    if online_waiting:
        draw_online_waiting()
        clock.tick(60)
        continue
    if move_list_mode:
        draw_move_list()
        clock.tick(60)
        continue
    if title_mode:
        draw_title()
        clock.tick(60)
        continue
    if select_mode:
        draw_select()
        clock.tick(60)
        continue
    if paused:
        draw_pause()
        clock.tick(60)
        continue
    if hitstop > 0:
        if online and online_battle_started:
            if online_prepare_frame() is None:
                continue
        hitstop = hitstop - 1
        shake = 6
        clock.tick(60)
        continue

    if online and online_battle_started:
        keys = online_prepare_frame()
        if keys is None:
            continue
    else:
        keys = pygame.key.get_pressed()
    # P1攻撃ボタン: AI戦・トレーニングは前の配置（J/K/L/U/I/O/M）、2P VSだけ新配置（F/G/H/R/T/Y/B）。
    # 移動・ガード・しゃがみ・超必殺（A/D/W/S/X/SPACE）はどちらの配置でも同じ。
    if two_player:
        p1_punch_held = bool(keys[pygame.K_f])
        p1_kick_held = bool(keys[pygame.K_g])
        p1_projectile_held = bool(keys[pygame.K_h])
        p1_special_u_held = bool(keys[pygame.K_r])
        p1_special_i_held = bool(keys[pygame.K_t])
        p1_special_o_held = bool(keys[pygame.K_y])
        p1_koma_fire_held = bool(keys[pygame.K_b])
        p1_heavy_held = bool(keys[pygame.K_LSHIFT])
    else:
        p1_punch_held = bool(keys[pygame.K_j])
        p1_kick_held = bool(keys[pygame.K_k])
        p1_projectile_held = bool(keys[pygame.K_l])
        p1_special_u_held = bool(keys[pygame.K_u])
        p1_special_i_held = bool(keys[pygame.K_i])
        p1_special_o_held = bool(keys[pygame.K_o])
        p1_koma_fire_held = bool(keys[pygame.K_m])
        p1_heavy_held = bool(keys[pygame.K_LSHIFT]) or bool(keys[pygame.K_RSHIFT])
    # P2キー（2P VSだけ）: J左 Kガード Iジャンプ L右 ¥しゃがみ / ;パンチ :キック ]飛び道具
    # O=U必殺 P=I必殺 @=O必殺 Enter超必殺 /コマファイアー 右Shift+;・:=強攻撃
    p2_left_held = bool(keys[pygame.K_j])
    p2_right_held = bool(keys[pygame.K_l])
    p2_guard_held = bool(keys[pygame.K_k])
    p2_jump_held = bool(keys[pygame.K_i])
    p2_crouch_held = bool(keys[P2_KEY_CROUCH]) or bool(keys[pygame.K_BACKSLASH]) or "¥" in p2_symbol_held
    _p2_watch = (pygame.K_j, pygame.K_k, pygame.K_l, pygame.K_i,
                 P2_KEY_PUNCH, P2_KEY_KICK, P2_KEY_PROJECTILE, P2_KEY_SPECIAL_O, P2_KEY_CROUCH,
                 pygame.K_o, pygame.K_p, pygame.K_SLASH, pygame.K_RETURN, pygame.K_KP_ENTER,
                 pygame.K_RSHIFT)
    _p2_cur = {k for k in _p2_watch if keys[k]}
    # 記号キーは日本語キーボードでキーコードが変わっても、入力文字から同じキーとして数える
    for _sym, _key in P2_SYMBOL_TO_KEY.items():
        if _sym in p2_symbol_held:
            _p2_cur.add(_key)
    p2_pressed = _p2_cur - p2_prev_keys
    p2_prev_keys = _p2_cur
    # トレーニング中はHキーで技説明を開ける（前の配置。試合を止めて表示、戻ると再開）
    if training and keys[pygame.K_h] and not prev_move_list_key:
        move_list_mode = True
        move_list_scroll = 0
        move_list_return = "training"
        move_list_select = characters.index(player_char)
    prev_move_list_key = keys[pygame.K_h]
    if keys[pygame.K_F2] and not prev_f2 and not two_player and not match_end_input_locked() and not (game_over and not training and (player_wins >= wins_needed() or enemy_wins >= wins_needed())):
        training = not training
        player_hp = max_hp_for(player_char)
        enemy_hp = max_hp_for(enemy_char)
        game_over = False
        time_left = 99
        frame_count = 0
        round_counted = False
        enemy_timer = 0
        enemy_stun = 0
        player_stun = 0
        enemy_curry_active = False
        combo_count = 0
        combo_damage = 0
        combo_timer = 0
        combo_active = False
        p2_combo_count = 0
        p2_combo_damage = 0
        p2_combo_timer = 0
        p2_combo_active = False
        clear_combo_route(p1_route); clear_combo_route(p2_route)
        p1_buffered_kind = ""; p1_buffer_timer = 0; p2_buffered_kind = ""; p2_buffer_timer = 0
        damage_popups = []
        cutin_timer = 0; cutin_owner = ""; super_timer = 0; enemy_super_timer = 0
        curry_rain = []; enemy_curry_rain = []; enemy_flag_timer = 0
        clash_particles = []; clash_flashes = []
        clear_mur_state()
        clear_komai_state()
        clear_gt_state()
        clear_kmr_state()
        clear_yaju_state()
        clear_gaki_state()
        clear_katsuragi_state()
        clear_kbtit_state()
        clear_hideshi_state()
        player_hp = player_max_hp()
        enemy_hp = enemy_max_hp()
        print("練習場 ON" if training else "練習場 OFF")
    prev_f2 = keys[pygame.K_F2]
    frame_black_flash_on_player = False
    frame_black_flash_on_enemy = False
    prev_enemy_hp = enemy_hp
    prev_player_hp = player_hp
    _frame_start_player_stun = player_stun
    _frame_start_enemy_stun = enemy_stun
    _frame_start_player_hit_heavy = player_hit_heavy
    _frame_start_enemy_hit_heavy = enemy_hit_heavy
    # GAKI捌き: フレーム番号と、攻撃開始検出用の前フレーム状態
    gaki_frame = gaki_frame + 1
    gaki_snapshot = {
        "enemy_timer": enemy_timer, "enemy_attack_kind": enemy_attack_kind,
        "enemy_flag_timer": enemy_flag_timer,
        "enemy_mur_grab_startup": enemy_mur_grab_startup,
        "enemy_mur_sword_thrust_timer": enemy_mur_sword_thrust_timer,
        "enemy_komai_charge_frames": enemy_komai_charge_frames,
        "enemy_komai_fire_timer": enemy_komai_fire_timer,
        "enemy_gt_drill_timer": enemy_gt_drill_timer,
        "enemy_gt_dropkick_timer": enemy_gt_dropkick_timer,
        "enemy_kmr_lightning_timer": enemy_kmr_lightning_timer,
        "cutin_owner": cutin_owner,
        "player_sleep_timer": player_sleep_timer,
        "enemy_sleep_timer": enemy_sleep_timer,
        "mur_grab_state": mur_grab_state,
        "enemy_curry_active": enemy_curry_active,
        "enemy_kbtit_plant_timer": enemy_kbtit_plant_timer,
        "p2_attack_timer": p2_attack_timer,
        "p2_attack_kind": p2_attack_kind,
    }
    if player_mirror_timer > 0:
        player_mirror_timer = player_mirror_timer - 1
    if enemy_mirror_timer > 0:
        enemy_mirror_timer = enemy_mirror_timer - 1
    if player_mirror_pose_timer > 0:
        player_mirror_pose_timer = player_mirror_pose_timer - 1
    if enemy_mirror_pose_timer > 0:
        enemy_mirror_pose_timer = enemy_mirror_pose_timer - 1
    if enemy_mirror_cooldown > 0:
        enemy_mirror_cooldown = enemy_mirror_cooldown - 1
    if gaki_threat_button and (cutin_timer > 0 or intro_timer > 0 or enemy_stun > 0):
        gaki_threat_deadline = gaki_threat_deadline + 1  # 止まっている間は受付も止まる
    if gaki_threat_button and gaki_frame > gaki_threat_deadline:
        gaki_threat_button = ""
        gaki_threat_damage = 0
    if enemy_gaki_threat_button and (cutin_timer > 0 or intro_timer > 0 or player_stun > 0):
        enemy_gaki_threat_deadline = enemy_gaki_threat_deadline + 1
    if enemy_gaki_threat_button and gaki_frame > enemy_gaki_threat_deadline:
        enemy_gaki_threat_button = ""
        enemy_gaki_threat_damage = 0
    # アイスティーの睡眠: 5秒間操作不能（のけぞりを維持して入力・AIを止める）
    if player_sleep_timer > 0 and cutin_timer == 0 and not game_over:
        player_sleep_timer = player_sleep_timer - 1
        player_stun = max(player_stun, 5)
        dash_timer = 0
    if enemy_sleep_timer > 0 and cutin_timer == 0 and not game_over:
        enemy_sleep_timer = enemy_sleep_timer - 1
        enemy_stun = max(enemy_stun, 5)
        enemy_dash_timer = 0
        enemy_guard_timer = 0
    if yaju_transform_timer > 0 and cutin_timer == 0:
        yaju_transform_timer = yaju_transform_timer - 1
    if enemy_yaju_transform_timer > 0 and cutin_timer == 0:
        enemy_yaju_transform_timer = enemy_yaju_transform_timer - 1
    if yaju_ice_tea_timer > 0 and cutin_timer == 0:
        yaju_ice_tea_timer = yaju_ice_tea_timer - 1
    if enemy_yaju_ice_tea_timer > 0 and cutin_timer == 0:
        enemy_yaju_ice_tea_timer = enemy_yaju_ice_tea_timer - 1
    komai_busy = (komai_charge_frames > 0 or komai_charge_release_timer > 0 or komai_cola_timer > 0
                  or komai_tackle_timer > 0 or komai_breathless_timer > 0 or komai_fire_timer > 0
                  or katsuragi_super_state != "" or katsuragi_mikiri_timer > 0
                  or katsuragi_plant_timer > 0)  # 葛城の見切り/素手/超必殺中も動けない
    gt_busy = (gt_drill_timer > 0 or gt_drum_timer > 0 or gt_dropkick_timer > 0)
    kmr_busy = (kmr_lightning_timer > 14 or kmr_barrage_timer > 0)
    guarding = keys[pygame.K_s] and on_ground and intro_timer == 0 and cutin_timer == 0 and not game_over and player_stun == 0 and attack_timer == 0 and mur_grab_state == "" and not komai_busy and not gt_busy and not kmr_busy
    crouching = keys[pygame.K_x] and on_ground and intro_timer == 0 and cutin_timer == 0 and not game_over and player_stun == 0 and mur_grab_state == "" and not komai_busy and not gt_busy and not kmr_busy
    if guarding and not prev_guarding:
        guard_frames = 0
    elif guarding:
        guard_frames = guard_frames + 1
    prev_guarding = guarding
    just_guard = guarding and guard_frames < 3
    if enemy_stun > 0:
        enemy_stun = enemy_stun - 1
    if player_stun> 0:
        player_stun = player_stun -1
    if enemy_down_timer > 0:
        enemy_down_timer = enemy_down_timer - 1
        if enemy_down_timer == 0 and not game_over and not training:
            enemy_invuln_timer = max(enemy_invuln_timer, WAKEUP_INVULN_FRAMES)
            enemy_wakeup_invuln = True
    if player_down_timer > 0:
        player_down_timer = player_down_timer - 1
        if player_down_timer == 0 and not game_over and not training:
            player_invuln_timer = max(player_invuln_timer, WAKEUP_INVULN_FRAMES)
            player_wakeup_invuln = True
    if player_invuln_timer > 0:
        player_invuln_timer = player_invuln_timer - 1
        if player_invuln_timer == 0:
            player_wakeup_invuln = False
    if enemy_invuln_timer > 0:
        enemy_invuln_timer = enemy_invuln_timer - 1
        if enemy_invuln_timer == 0:
            enemy_wakeup_invuln = False
    if attack_timer > 0 and cutin_timer == 0:
        attack_timer = attack_timer - 1
    # SF風コンボ受付タイマー（ヒットストップ/カットイン中は止まる）
    if cutin_timer == 0:
        for _route in (p1_route, p2_route):
            if _route["window"] > 0:
                _route["window"] = _route["window"] - 1
                if _route["window"] == 0 and _route["cancel_window"] == 0:
                    _route["history"] = []
            if _route["cancel_window"] > 0:
                _route["cancel_window"] = _route["cancel_window"] - 1
            if _route["flash"] > 0:
                _route["flash"] = _route["flash"] - 1
        if p1_buffer_timer > 0:
            p1_buffer_timer = p1_buffer_timer - 1
            if p1_buffer_timer == 0:
                p1_buffered_kind = ""
        if p2_buffer_timer > 0:
            p2_buffer_timer = p2_buffer_timer - 1
            if p2_buffer_timer == 0:
                p2_buffered_kind = ""
        # 必殺技でキャンセルした瞬間を検出（通常技の硬直中に必殺技が始まった）
        if (p1_route["cancel_window"] > 0 and attack_timer > 0
                and player_attack_kind not in ATTACKS and player_attack_kind):
            consume_combo_cancel(p1_route)
        if (two_player and p2_route["cancel_window"] > 0 and p2_attack_timer > 0
                and p2_attack_kind not in ATTACKS and p2_attack_kind):
            consume_combo_cancel(p2_route)
    if curry_pose_timer > 0 and cutin_timer == 0:
        curry_pose_timer = curry_pose_timer - 1
    if enemy_curry_pose_timer > 0 and cutin_timer == 0:
        enemy_curry_pose_timer = enemy_curry_pose_timer - 1
    if player_guard_hit_timer > 0:
        player_guard_hit_timer = player_guard_hit_timer - 1
    if enemy_guard_timer > 0:
        enemy_guard_timer = enemy_guard_timer - 1
    if enemy_crouch_timer > 0:
        enemy_crouch_timer = enemy_crouch_timer - 1
    enemy_crouching = enemy_crouch_timer > 0 and enemy_on_ground
    if two_player:
        # P2のしゃがみは¥押しっぱなし（攻撃中・被弾中・睡眠中はしゃがめない）
        p2_crouching = (p2_crouch_held and enemy_on_ground and intro_timer == 0 and cutin_timer == 0
                        and not game_over and enemy_stun == 0 and enemy_sleep_timer == 0
                        and mur_grab_state == "" and p2_attack_timer == 0)
        enemy_crouching = p2_crouching
    else:
        p2_crouching = False
    if not game_over and not training and intro_timer == 0 and cutin_timer == 0:
        frame_count =frame_count + 1
        if frame_count  >= 60:
            frame_count=0
            if time_left  > 0:
                time_left = time_left - 1
            if time_left == 0 :
                game_over = True
                time_up = True
                if player_hp / player_max_hp() > enemy_hp / enemy_max_hp():
                    print("TIME OUT! P1 WIN!")
                elif enemy_hp / enemy_max_hp() > player_hp / player_max_hp():
                    print("TIME OUT! P2 WIN!")
                else:
                    print("TIME OUT! DRAW!")
    if game_over and not round_counted:
        round_counted = True
        if player_hp / player_max_hp() > enemy_hp / enemy_max_hp():
            player_wins = player_wins + 1
        elif enemy_hp / enemy_max_hp() > player_hp / player_max_hp():
            enemy_wins = enemy_wins + 1
        print("P1",player_wins,"-",enemy_wins,"P2")
        if player_wins >= wins_needed():
            print("P1 MATCH WIN!")
        elif enemy_wins >= wins_needed():
            print("P2 MATCH WIN!")
        if arcade and (player_wins >= 1 or enemy_wins >= 1):
            if player_wins >= 1:
                arcade_streak = arcade_streak + 1
                arcade_defeated.add(enemy_char)
                if len(arcade_defeated) >= len(characters) - 1:
                    arcade_clear = True
                print("ARCADE", arcade_streak, "連勝")
            else:
                arcade_gameover = True
                print("ARCADE GAME OVER", arcade_streak, "連勝")
        if not training and (player_wins >= wins_needed() or enemy_wins >= wins_needed()):
            # 試合（2本先取）が終わったら必殺技ゲージをリセット。ラウンド間は持ち越し
            # アーケードは勝ち進む間ゲージ持ち越し（負け/クリア後はリセット）
            if not (arcade and player_wins >= 1 and not arcade_clear):
                super_gauge = 0
            enemy_super_gauge = 0
            # 試合終了後3秒間（180フレーム）は何のキーも受け付けない
            match_end_lock_timer = 180
            request_rematch = False
    match_over = player_wins >= wins_needed() or enemy_wins >= wins_needed()
    if game_over and not training and not match_over:
        round_end_timer = round_end_timer + 1
        if round_end_timer >= 210:  # 約3.5秒で自動的に次ラウンドへ（試合終了後は自動で始めない）
            request_rematch = True
    if game_over and request_rematch and match_end_input_locked():
        request_rematch = False
    if game_over and request_rematch:
        request_rematch = False
        if arcade and (player_wins >= 1 or enemy_wins >= 1):
            arcade_carry_gauge = super_gauge
            if arcade_gameover or arcade_clear:
                # ゲームオーバー/クリア後のN: 最初から（クリア後はエンドレスとして連勝継続も可だが記録はリセット）
                arcade_streak = 0
                arcade_defeated = set()
                arcade_clear = False
                arcade_gameover = False
                arcade_carry_gauge = 0
            _pool = [c for c in characters if c != player_char and c not in arcade_defeated]
            if not _pool:
                arcade_defeated = set()
                _pool = [c for c in characters if c != player_char]
            enemy_char = random.choice(_pool)
            enemy_select = characters.index(enemy_char)
            stage_select = random.randrange(len(stages))
            print("ARCADE 次の相手:", char_names[enemy_char], "ステージ:", stages[stage_select][1])
        round_end_timer = 0
        match_end_lock_timer = 0
        player_x = 100
        player_y = 300
        velocity_y = 0
        on_ground = True
        enemy_x = 650
        player_hp = player_max_hp()
        enemy_hp = enemy_max_hp()
        enemy_timer = 0
        enemy_attack = 1
        enemy_attack_kind = "light_punch"
        player_attack_kind = ""
        attack_timer = 0
        p2_attack_timer = 0; p2_attack_kind = ""; p2_pending_kind = ""; p2_pending_timer = 0
        p2_punch_pressed = False; p2_kick_pressed = False
        p2_jump_used = False; p2_curry_cooldown = 0; p2_super_buffer = 0
        enemy_parry_timer = 0; enemy_parry_cooldown = 0
        enemy_gaki_threat_button = ""; enemy_gaki_threat_damage = 0; enemy_gaki_threat_attempted = False
        jump_kick_used = False
        dive_kick_active = False; dive_kick_hit_done = False
        enemy_dive_active = False; enemy_dive_hit_done = False
        enemy_curry_active = False
        curry_active = False
        shankh_parry_timer = 0; flag_timer = 0; curry_fist_timer = 0; super_timer = 0; curry_rain = []
        enemy_flag_timer = 0; enemy_curry_fist_timer = 0; enemy_super_timer = 0; enemy_curry_rain = []
        cutin_timer = 0; cutin_owner = ""; clash_particles = []; clash_flashes = []
        clear_mur_state()
        clear_komai_state()
        clear_gt_state()
        clear_kmr_state()
        clear_yaju_round_state()
        clear_gaki_round_state()
        clear_katsuragi_state()
        clear_kbtit_state()
        clear_hideshi_state()
        player_down_timer = 0; enemy_down_timer = 0; player_stun = 0; enemy_stun = 0
        player_invuln_timer = 0; enemy_invuln_timer = 0; player_wakeup_invuln = False; enemy_wakeup_invuln = False
        combo_count = 0; combo_damage = 0; combo_timer = 0; combo_active = False
        p2_combo_count = 0; p2_combo_damage = 0; p2_combo_timer = 0; p2_combo_active = False
        clear_combo_route(p1_route); clear_combo_route(p2_route)
        p1_buffered_kind = ""; p1_buffer_timer = 0; p2_buffered_kind = ""; p2_buffer_timer = 0
        game_over = False
        frame_count = 0
        time_left = 99
        round_counted = False
        if player_wins >= wins_needed() or enemy_wins >= wins_needed():
            # 新しい試合の開始時もゲージ0から（ラウンド間ではリセットしない）
            # ビースト化も新しい試合では元に戻る（試合の中では戻れない）
            player_wins = 0
            enemy_wins = 0
            super_gauge = 0
            enemy_super_gauge = 0
            clear_yaju_state()
            clear_gaki_state()
            player_hp = player_max_hp()
            enemy_hp = enemy_max_hp()
        time_up = False
        intro_timer = 90
        announce_timer = 90
        ko_timer = 0
        ko_angle = 0
        ko_vy = 0
        print("再戦！")
        if arcade:
            super_gauge = arcade_carry_gauge
    if tap_timer > 0:
        tap_timer = tap_timer - 1
    if intro_timer == 0 and cutin_timer == 0 and keys[pygame.K_a] and not prev_a and on_ground and player_stun == 0 and attack_timer == 0 and not crouching and not komai_busy and not gt_busy and not kmr_busy:
        if tap_direction == -1 and tap_timer > 0:
            dash_timer = 12
            dash_direction = -1
            player_step_window = 26
            tap_timer = 0
        else:
            tap_direction = -1
            tap_timer = 15
    if intro_timer == 0 and cutin_timer == 0 and keys[pygame.K_d] and not prev_d and on_ground and player_stun == 0 and attack_timer == 0 and not crouching and not komai_busy and not gt_busy and not kmr_busy:
        if tap_direction == 1 and tap_timer > 0:
            dash_timer = 12
            dash_direction = 1
            player_step_window = 26
            tap_timer = 0
        else:
            tap_direction = 1
            tap_timer = 15
    prev_a = keys[pygame.K_a]
    prev_d = keys[pygame.K_d]
    if dash_timer > 0 and intro_timer == 0 and cutin_timer == 0:
        player_x = player_x + (13 if katsuragi_barehand else 12) * dash_direction
        dash_timer = dash_timer - 1
    if player_step_window > 0:
        player_step_window = player_step_window - 1
    if enemy_step_window > 0:
        enemy_step_window = enemy_step_window - 1
    vertical_dive = (not on_ground and keys[pygame.K_w] and keys[pygame.K_x]
                     and intro_timer == 0 and cutin_timer == 0 and not game_over and player_stun == 0)
    if intro_timer == 0 and cutin_timer == 0 and keys[pygame.K_a] and player_stun == 0 and attack_timer == 0 and not crouching and not vertical_dive and not komai_busy and not gt_busy and not kmr_busy:
        player_x = player_x - (6 if katsuragi_barehand else 5)  # 葛城・素手は移動も速い
    if intro_timer == 0 and cutin_timer == 0 and keys[pygame.K_d] and player_stun == 0 and attack_timer == 0 and not crouching and not vertical_dive and not komai_busy and not gt_busy and not kmr_busy:
        player_x = player_x + (6 if katsuragi_barehand else 5)
    if vertical_dive:
        # 空中W+X: その場でまっすぐ急降下（横移動なし）
        velocity_y = max(velocity_y, 16)
        player_vx = 0
    if intro_timer == 0 and cutin_timer == 0 and keys[pygame.K_w] and on_ground and player_stun == 0 and attack_timer == 0 and not crouching and not komai_busy and not gt_busy and not kmr_busy:
        velocity_y = -15
        on_ground = False

    velocity_y = velocity_y + 1
    player_y = player_y + velocity_y

    if player_y >= 300:
        player_y = 300
        velocity_y = 0
        on_ground = True
        jump_kick_used = False
    if enemy_x >= player_x:
        facing = 1
    else:
        facing = -1
    if player_x < 0:
        player_x = 0
    if player_x > 750:
        player_x = 750
    if enemy_x < 0:
        enemy_x = 0
    if enemy_x> 750:
        enemy_x = 750
    player_rect = pygame.Rect(player_x,player_y + (50 if crouching else 0),50,(30 if crouching else 80))
    enemy_komai_busy = (enemy_komai_charge_frames > 0 or enemy_komai_charge_release_timer > 0 or enemy_komai_cola_timer > 0
                        or enemy_komai_tackle_timer > 0 or enemy_komai_breathless_timer > 0 or enemy_komai_counter_timer > 0 or enemy_komai_fire_timer > 0
                        or enemy_katsuragi_super_state != "" or enemy_katsuragi_mikiri_timer > 0
                        or enemy_katsuragi_plant_timer > 0)
    enemy_gt_busy = (enemy_gt_drill_timer > 0 or enemy_gt_drum_timer > 0 or enemy_gt_dropkick_timer > 0)
    enemy_kmr_busy = (enemy_kmr_lightning_timer > 14 or enemy_kmr_barrage_timer > 0)
    if p2_attack_timer > 0 and cutin_timer == 0:
        p2_attack_timer = p2_attack_timer - 1
    if p2_curry_cooldown > 0:
        p2_curry_cooldown = p2_curry_cooldown - 1
    if enemy_parry_timer > 0:
        enemy_parry_timer = enemy_parry_timer - 1
    if enemy_parry_cooldown > 0:
        enemy_parry_cooldown = enemy_parry_cooldown - 1
    # P2ガード（Kキー）。押した直後3Fはジャストガード
    p2_guarding = (two_player and p2_guard_held and enemy_on_ground
                   and intro_timer == 0 and cutin_timer == 0 and not game_over and enemy_stun == 0
                   and enemy_sleep_timer == 0 and p2_attack_timer == 0 and mur_grab_state == ""
                   and not enemy_komai_busy and not enemy_gt_busy and not enemy_kmr_busy
                   and enemy_flag_timer == 0 and enemy_mur_grab_startup == 0)
    if p2_guarding and not p2_prev_guarding:
        p2_guard_frames = 0
    elif p2_guarding:
        p2_guard_frames = p2_guard_frames + 1
    p2_prev_guarding = p2_guarding
    p2_just_guard = p2_guarding and p2_guard_frames < 3
    if two_player:
        # --- P2移動（2人プレイ）: J左/L右、2回押しでステップ、Iジャンプ、Kガード、空中I+¥で垂直落下 ---
        if p2_tap_timer > 0:
            p2_tap_timer = p2_tap_timer - 1
        _p2_can_move = (intro_timer == 0 and cutin_timer == 0 and not game_over and enemy_stun == 0
                        and enemy_sleep_timer == 0 and p2_attack_timer == 0 and not p2_crouching
                        and mur_grab_state == "" and not enemy_komai_busy and not enemy_gt_busy and not enemy_kmr_busy)
        if _p2_can_move and enemy_on_ground:
            for _held, _prev, _dir in ((p2_left_held, p2_prev_left, -1), (p2_right_held, p2_prev_right, 1)):
                if _held and not _prev:
                    if p2_tap_direction == _dir and p2_tap_timer > 0:
                        enemy_dash_timer = 12
                        enemy_dash_direction = _dir
                        enemy_step_window = 26
                        p2_tap_timer = 0
                    else:
                        p2_tap_direction = _dir
                        p2_tap_timer = 15
        p2_prev_left = p2_left_held
        p2_prev_right = p2_right_held
        _p2_vertical_dive = (not enemy_on_ground and p2_jump_held and p2_crouch_held
                             and intro_timer == 0 and cutin_timer == 0 and not game_over and enemy_stun == 0)
        if _p2_can_move and not _p2_vertical_dive:
            if p2_left_held:
                enemy_x = enemy_x - (6 if enemy_katsuragi_barehand else 5)
            if p2_right_held:
                enemy_x = enemy_x + (6 if enemy_katsuragi_barehand else 5)
        if _p2_vertical_dive:
            enemy_velocity_y = max(enemy_velocity_y, 16)
            enemy_vx = 0
        if _p2_can_move and p2_jump_held and enemy_on_ground and not p2_crouch_held:
            enemy_velocity_y = -15
            enemy_on_ground = False
    if intro_timer == 0 and cutin_timer == 0 and enemy_flag_timer == 0 and enemy_super_timer <= 95 and mur_grab_state == "" and not enemy_komai_busy and not enemy_gt_busy and not enemy_kmr_busy and not training and not two_player and abs(enemy_x - player_x) > 250 and enemy_dash_timer == 0 and random.randint(1,100) <= params[difficulty]["guard"] // 5:
        enemy_dash_timer = 12
        enemy_dash_direction = (1 if player_x > enemy_x else - 1)
        enemy_step_window = 40
        if random.random() < 0.65:
            # ステップ後に踏み込み技を出す予約（ステップ無しでは出ない）
            enemy_attack_kind = random.choice(["forward_punch", "forward_kick"])
            enemy_attack = 1 if enemy_attack_kind == "forward_punch" else 2
            enemy_timer = max(enemy_timer, params[difficulty]["interval"] - 14)
    if enemy_dash_timer >0 and intro_timer == 0 and cutin_timer == 0:
        enemy_x = enemy_x + 12 * enemy_dash_direction
        enemy_dash_timer = enemy_dash_timer - 1
    if intro_timer == 0 and cutin_timer == 0 and enemy_flag_timer == 0 and enemy_super_timer <= 95 and mur_grab_state == "" and not enemy_komai_busy and not enemy_gt_busy and not enemy_kmr_busy and not training and not two_player and not game_over and enemy_stun == 0 and not enemy_crouching:
        if enemy_retreat_timer > 0:
            enemy_retreat_timer = enemy_retreat_timer - 1
            enemy_x = enemy_x + (params[difficulty]["speed"] + (1 if enemy_katsuragi_barehand else 0)) * facing
        elif enemy_x > player_x + 60:
            enemy_x = enemy_x - params[difficulty]["speed"] - (1 if enemy_katsuragi_barehand else 0)
        elif enemy_x<player_x - 60:
            enemy_x = enemy_x + params[difficulty]["speed"] + (1 if enemy_katsuragi_barehand else 0)
    enemy_rect = pygame.Rect(enemy_x,enemy_y + (50 if enemy_crouching else 0),50,(30 if enemy_crouching else 80))
    if enemy_dive_active and not enemy_on_ground and not (two_player and p2_jump_held and p2_crouch_held):
        enemy_vx = 7 * enemy_dive_direction
    if dive_kick_active and not on_ground and not vertical_dive:
        player_vx = 7 * dive_direction
    enemy_x = enemy_x + enemy_vx
    enemy_vx = enemy_vx * 0.8
    player_x = player_x + player_vx
    player_vx = player_vx * 0.8
    enemy_color = (255,80,80)
    if intro_timer == 0 and cutin_timer == 0 and enemy_flag_timer == 0 and mur_grab_state == "" and not enemy_komai_busy and not enemy_gt_busy and not enemy_kmr_busy and enemy_stun == 0 and not training and not two_player and not game_over and enemy_on_ground and (random.randint(1,180) == 1 or random.randint(1,300) == 1 or (curry_active and abs(curry_x - enemy_x) < 150 and random.randint(1,100) <= params[difficulty]["guard"] // 10) or (mur_super_ball is not None and not mur_super_ball[3] and abs(mur_super_ball[0] - enemy_x) < 210 and random.randint(1,100) <= params[difficulty]["guard"] // 3)):
        enemy_velocity_y = -15
        enemy_on_ground = False
    if intro_timer == 0 and cutin_timer == 0 and enemy_flag_timer == 0 and mur_grab_state == "" and enemy_stun == 0 and not training and not two_player and curry_active and abs(curry_x - enemy_x) < 200 and enemy_on_ground and enemy_crouch_timer == 0 and random.randint(1,100) <= params[difficulty]["guard"] // 10:
        enemy_crouch_timer = 25
    enemy_velocity_y = enemy_velocity_y + 1
    enemy_y = enemy_y + enemy_velocity_y

    if enemy_y >= 300:
        enemy_y = 300
        enemy_velocity_y = 0
        enemy_on_ground = True
        p2_jump_used = False
    if player_rect.colliderect(enemy_rect):
       enemy_color = (255,220,0)
    if facing == 1:
        punch_rect = pygame.Rect(player_x + 50,player_y + (50 if crouching else 20),30,20)
        kick_rect = pygame.Rect(player_x + 50,player_y + (60 if crouching else 50),45,20)
        enemy_punch_rect = pygame.Rect(enemy_x - 30,enemy_y + (50 if enemy_crouching else 20),30,20)
    else:
        punch_rect = pygame.Rect(player_x - 30,player_y + (50 if crouching else 20),30,20)
        kick_rect = pygame.Rect(player_x - 45,player_y + (50 if crouching else 20),45,20)
        enemy_punch_rect = pygame.Rect(enemy_x +50, enemy_y + 20, 30, 20)
    if facing == 1:
        enemy_kick_rect = pygame.Rect(enemy_x - 45,enemy_y + (60 if crouching else 50),45,20)
    else:
        enemy_kick_rect = pygame.Rect(enemy_x + 50,enemy_y + (60 if crouching else 50),45,20)

    # 超必殺カットイン: 終わったらカレーの雨が始まる
    if cutin_timer > 0:
        cutin_timer = cutin_timer - 1
        if cutin_timer == 0:
            if cutin_owner == "player":
                if player_char == "blue_suit" and cutin_kind == "beast":
                    # ビースト化: HPが6割になる代わり攻撃力2倍。一度なったら戻れない。変身時に爆発
                    yaju_beast = True
                    yaju_transform_timer = 55
                    player_hp = max(1, int(round(player_hp * YAJU_BEAST_HP_RATIO)))
                    prev_player_hp = player_hp  # HP減少は被弾ではない（ゲージ・カウンター対象にしない）
                    yaju_explosions.append([player_x + 25, player_y + 35, 30])
                    spawn_clash_effect(player_x + 25, player_y + 35)
                    shake = max(shake, 9)
                    hitstop = max(hitstop, 5)
                    skill_text = "ビースト化！ HP6割・攻撃力2倍"
                    skill_text_timer = 80
                    print("ビースト化！ HP", player_hp, "/", player_max_hp(), "攻撃力2倍")
                    if not game_over and abs(enemy_x - player_x) <= YAJU_BEAST_EXPLOSION_RADIUS and enemy_y > 170:
                        enemy_guarded = (two_player and p2_guarding) or (enemy_sleep_timer == 0 and not training and not two_player
                                         and random.randint(1,100) <= params[difficulty]["guard"])
                        dmg = YAJU_BEAST_EXPLOSION_CHIP if enemy_guarded else YAJU_BEAST_EXPLOSION_DAMAGE
                        enemy_hp = max(0, enemy_hp - dmg)
                        enemy_vx = (4 if enemy_guarded else 11) * (1 if enemy_x >= player_x else -1)
                        enemy_stun = 0 if enemy_guarded else max(enemy_stun, 30)
                        enemy_hit_heavy = not enemy_guarded
                        if enemy_guarded:
                            enemy_guard_timer = 14
                        elif enemy_sleep_timer == 0:
                            enemy_velocity_y = -7
                            enemy_on_ground = False
                        print("ビースト化の爆発命中！", dmg, "P2 HP:", enemy_hp)
                        if enemy_hp <= 0:
                            game_over = True
                            print("K.O.!")
                elif player_char == "blue_suit" and cutin_kind == "ice_tea":
                    # アイスティー: 相手を5秒眠らせて操作不能にする
                    # ただしアーマー付与中のKOMAIは眠らず、チャージも中断しない
                    yaju_ice_tea_timer = 55
                    if enemy_char == "black_jacket" and enemy_komai_armor_timer > 0:
                        skill_text = "アイスティー！ しかしアーマーで眠らない"
                        skill_text_timer = 80
                        print("アイスティー！ P2 KOMAIはアーマーで眠らない")
                    else:
                        enemy_sleep_timer = YAJU_SLEEP_FRAMES
                        enemy_stun = max(enemy_stun, 5)
                        enemy_dash_timer = 0
                        enemy_dive_active = False
                        enemy_guard_timer = 0
                        skill_text = "アイスティー！ 相手は眠った（5秒）"
                        skill_text_timer = 80
                        print("アイスティー！ P2は5秒眠る")
                elif player_char == "black_jacket":
                    # ショルダータックル開始（走るほど威力アップ、ジャンプで回避可能）
                    komai_tackle_timer = 130
                    komai_tackle_dir = facing
                    komai_tackle_distance = 0.0
                    komai_tackle_hit_done = False
                    komai_fatigue = min(100.0, komai_fatigue + 9)
                elif player_char == "white_tshirt":
                    # 嘘つけ絶対見てたゾ！ 巨大弾（ジャンプでよけられる高さ）
                    mur_super_ball = [player_x + 25 + facing * 85, 330, facing, False, False]
                elif player_char == "long_coat":
                    # なめてんじゃねーぞ！ 近距離なら必中の拳連打。遠いと空振り
                    kmr_barrage_dir = facing
                    if abs(enemy_x - player_x) <= KMR_BARRAGE_RANGE:
                        player_x = max(0, min(750, enemy_x - facing * 85))
                        kmr_barrage_timer = kmr_barrage_max_hits * 7
                        kmr_barrage_hits = 0
                        print("なめてんじゃねーぞ！ 拳連打開始", kmr_barrage_max_hits, "発")
                    else:
                        kmr_barrage_timer = max(14, kmr_barrage_max_hits * 3)
                        kmr_barrage_hits = 99
                        print("なめてんじゃねーぞ！ 遠くて空振り")
                elif cutin_kind == "gaki_super":
                    # 捌き10回: ロケットランチャー＆マシンガン（確定勝利）
                    gaki_super_timer = 170
                    gaki_super_owner = "player"
                    gaki_rockets = []; gaki_bullets = []
                elif player_char == "katana":
                    # 動くと当たらないだろ！？ SPACE長押しでチャージ、離すと壁までダッシュ
                    katsuragi_super_state = "charge"
                    katsuragi_super_charge = 0
                    katsuragi_super_dir = facing
                    skill_text = "SPACE長押しでチャージ、離すとダッシュ！"
                    skill_text_timer = 70
                elif player_char == "beige_coat":
                    # 影分身: 3回分の攻撃を無効化して煙と共に別の場所から湧く
                    gt_clone_charges = 3
                    gt_clone_pose_timer = 40
                    spawn_gt_smoke(player_x + 25, player_y + 35)
                    print("影分身！ 3回無効")
                elif player_char == "spear":
                    # kbtit超必殺は発動時にkbtit_super_timer開始済み（格子の金槍のみ）。
                    # Shankhのカレーの雨(super_timer/curry_rain)は絶対に発生させない。
                    super_timer = 0; curry_rain = []
                elif player_char == "blue_glasses":
                    # Shankh超必殺カレーマシンガンだけがカレーの雨を降らせる
                    super_timer = 150
            elif cutin_owner == "enemy":
                if enemy_char == "blue_suit" and cutin_kind == "beast":
                    enemy_yaju_beast = True
                    enemy_yaju_transform_timer = 55
                    enemy_hp = max(1, int(round(enemy_hp * YAJU_BEAST_HP_RATIO)))
                    prev_enemy_hp = enemy_hp
                    yaju_explosions.append([enemy_x + 25, enemy_y + 35, 30])
                    spawn_clash_effect(enemy_x + 25, enemy_y + 35)
                    shake = max(shake, 9)
                    hitstop = max(hitstop, 5)
                    skill_text = "P2 ビースト化！ HP6割・攻撃力2倍"
                    skill_text_timer = 80
                    print("P2ビースト化！ HP", enemy_hp, "/", enemy_max_hp(), "攻撃力2倍")
                    if not game_over and abs(enemy_x - player_x) <= YAJU_BEAST_EXPLOSION_RADIUS and player_y > 170:
                        blocked = guarding and player_sleep_timer == 0
                        dmg = 0 if (just_guard and blocked) else (YAJU_BEAST_EXPLOSION_CHIP if blocked else YAJU_BEAST_EXPLOSION_DAMAGE)
                        player_hp = max(0, player_hp - dmg)
                        player_vx = (0 if just_guard and blocked else (4 if blocked else 11)) * (1 if player_x >= enemy_x else -1)
                        player_stun = 0 if blocked else max(player_stun, 30)
                        player_hit_heavy = not blocked
                        if blocked:
                            player_guard_hit_timer = 14
                        elif player_sleep_timer == 0:
                            velocity_y = -7
                            on_ground = False
                        print("P2ビースト化の爆発命中！", dmg, "P1 HP:", player_hp)
                        if player_hp <= 0:
                            game_over = True
                            print("P1 K.O.!")
                elif enemy_char == "blue_suit" and cutin_kind == "ice_tea":
                    enemy_yaju_ice_tea_timer = 55
                    if player_char == "black_jacket" and komai_armor_timer > 0:
                        skill_text = "P2 アイスティー！ しかしアーマーで眠らない"
                        skill_text_timer = 80
                        print("P2アイスティー！ KOMAIはアーマーで眠らない")
                    else:
                        player_sleep_timer = YAJU_SLEEP_FRAMES
                        player_stun = max(player_stun, 5)
                        dash_timer = 0
                        dive_kick_active = False
                        skill_text = "P2 アイスティー！ 眠らされた（5秒）"
                        skill_text_timer = 80
                        print("P2アイスティー！ P1は5秒眠る")
                elif enemy_char == "black_jacket":
                    enemy_komai_tackle_timer = 130
                    enemy_komai_tackle_dir = -facing
                    enemy_komai_tackle_distance = 0.0
                    enemy_komai_tackle_hit_done = False
                    enemy_komai_fatigue = min(100.0, enemy_komai_fatigue + 9)
                elif enemy_char == "white_tshirt":
                    mur_super_ball = [enemy_x + 25 - facing * 85, 330, -facing, True, False]
                elif enemy_char == "long_coat":
                    enemy_kmr_barrage_dir = -facing
                    if abs(enemy_x - player_x) <= KMR_BARRAGE_RANGE:
                        enemy_x = max(0, min(750, player_x + facing * 85))
                        enemy_kmr_barrage_timer = enemy_kmr_barrage_max_hits * 7
                        enemy_kmr_barrage_hits = 0
                        print("P2なめてんじゃねーぞ！ 拳連打開始", enemy_kmr_barrage_max_hits, "発")
                    else:
                        enemy_kmr_barrage_timer = max(14, enemy_kmr_barrage_max_hits * 3)
                        enemy_kmr_barrage_hits = 99
                        print("P2なめてんじゃねーぞ！ 遠くて空振り")
                elif cutin_kind == "gaki_super":
                    gaki_super_timer = 170
                    gaki_super_owner = "enemy"
                    gaki_rockets = []; gaki_bullets = []
                elif enemy_char == "katana":
                    enemy_katsuragi_super_state = "charge"
                    enemy_katsuragi_super_charge = 0
                    enemy_katsuragi_super_dir = -facing
                    skill_text = "P2 Enter長押しでチャージ、離すとダッシュ！" if two_player else "P2 チャージ中…"
                    skill_text_timer = 70
                elif enemy_char == "beige_coat":
                    enemy_gt_clone_charges = 3
                    enemy_gt_clone_pose_timer = 40
                    spawn_gt_smoke(enemy_x + 25, enemy_y + 35)
                    print("P2影分身！ 3回無効")
                elif enemy_char == "spear":
                    # P2/CPU kbtit超必殺も格子の金槍のみ。カレーの雨は発生させない。
                    enemy_super_timer = 0; enemy_curry_rain = []
                elif enemy_char == "blue_glasses":
                    enemy_super_timer = 150
            cutin_owner = ""
            cutin_kind = ""
    if enemy_flag_cooldown > 0:
        enemy_flag_cooldown = enemy_flag_cooldown - 1
    if enemy_skill_cooldown > 0:
        enemy_skill_cooldown = enemy_skill_cooldown - 1
    if enemy_curry_fist_timer > 0:
        enemy_curry_fist_timer = enemy_curry_fist_timer - 1
    # --- Shankh固有スキル (R:パリイ T:フラッグ Y:カレー拳 SPACE:超必殺) ---
    # U/I/O（2P VS P1はR/T/Y）は発動ごとにゲージ消費。ゲージ不足では出ない（トレーニングは消費なし）
    # Lカレーバースト（2P VS P1はH）は全キャラ共通技なので消費なし。SPACEはゲージMAXで全消費
    is_shankh = (player_char == "blue_glasses")
    # 必殺キャンセル受付中は通常技の硬直中でも必殺技・超必殺を出せる
    p1_cancel_ready = (p1_route["cancel_window"] > 0 and attack_timer > 0
                       and player_attack_kind in ATTACKS)
    can_skill = is_shankh and intro_timer == 0 and cutin_timer == 0 and not game_over and player_stun == 0 and (attack_timer == 0 or p1_cancel_ready) and on_ground and not crouching
    if shankh_parry_timer > 0:
        shankh_parry_timer = shankh_parry_timer - 1
    if parry_cooldown > 0:
        parry_cooldown = parry_cooldown - 1
    if parry_success_timer > 0:
        parry_success_timer = parry_success_timer - 1
    if flag_cooldown > 0:
        flag_cooldown = flag_cooldown - 1
    if curry_fist_timer > 0:
        curry_fist_timer = curry_fist_timer - 1
    if skill_text_timer > 0:
        skill_text_timer = skill_text_timer - 1
    # GTは必殺技ゲージが20秒で自動でMAXまで溜まる（P1・P2両方。使った分も同じ速さで戻る）
    if intro_timer == 0 and not game_over:
        if player_char == "beige_coat":
            super_gauge = min(100, super_gauge + GT_GAUGE_FILL)
        if enemy_char == "beige_coat":
            enemy_super_gauge = min(100, enemy_super_gauge + GT_GAUGE_FILL)
    if can_skill and p1_special_u_held and not prev_u and parry_cooldown == 0 and not guarding and (training or super_gauge >= PARRY_COST):
        if not training:
            super_gauge = super_gauge - PARRY_COST
        shankh_parry_timer = 16
        parry_cooldown = 45
        attack_timer = 22
        player_attack_total = 22
        player_attack_kind = "parry"
        skill_text = "PARRY"
        skill_text_timer = 35
    if can_skill and p1_special_i_held and not prev_i and flag_cooldown == 0 and not guarding and (training or super_gauge >= FLAG_COST):
        if not training:
            super_gauge = super_gauge - FLAG_COST
        flag_timer = 42
        flag_hit_done = False
        flag_cooldown = 75
        attack_timer = 42
        player_attack_total = 42
        player_attack_kind = "flag"
        skill_text = "FLAG ATTACK!"
        skill_text_timer = 55
    if can_skill and p1_special_o_held and not prev_o and not guarding and (training or super_gauge >= CURRY_FIST_COST):
        if not training:
            super_gauge = super_gauge - CURRY_FIST_COST
        curry_fist_timer = 300
        attack_timer = 20
        player_attack_total = 20
        player_attack_kind = "curry_fist"
        skill_text = "カレー拳強化! 攻撃力1.5倍"
        skill_text_timer = 75
        print("カレー拳強化！ 5秒間攻撃力1.5倍")
    if can_skill and keys[pygame.K_SPACE] and not prev_space and not guarding and (super_gauge >= 100 or training):
        super_gauge = 0
        cutin_timer = CUTIN_FRAMES
        cutin_owner = "player"
        super_hits = 0
        attack_timer = 55
        player_attack_total = 55
        player_attack_kind = "super"
        curry_pose_timer = 55
        skill_text = ""
        skill_text_timer = 0
        print("超必殺 カレーマシンガン！")
    prev_u = p1_special_u_held
    prev_i = p1_special_i_held
    prev_o = p1_special_o_held
    prev_space = keys[pygame.K_SPACE]
    # --- MUR固有スキル (論理キー U:つかみ I:ぶち込んでやるぜ O:おっそうだな SPACE:嘘つけ絶対見てたゾ！ L:便乗バースト) ---
    # 通常必殺はどれもゲージ1/3消費。火力は低いが硬直が短く、のけぞりが長いのでコンボがつなげやすい
    # pressed_mashは論理キー（旧配置のキーコード）で持つ。2P VSの新キーはここで変換済み。
    _cur_mash = {k for k in (pygame.K_a, pygame.K_d, pygame.K_w, pygame.K_x, pygame.K_s, pygame.K_SPACE) if keys[k]}
    for _held, _logical in ((p1_punch_held, pygame.K_j), (p1_kick_held, pygame.K_k),
                            (p1_projectile_held, pygame.K_l), (p1_special_u_held, pygame.K_u),
                            (p1_special_i_held, pygame.K_i), (p1_special_o_held, pygame.K_o),
                            (p1_koma_fire_held, pygame.K_m)):
        if _held:
            _cur_mash.add(_logical)
    pressed_mash = _cur_mash - prev_mash_keys
    prev_mash_keys = _cur_mash
    # --- GAKInoShankh 捌き判定 ---
    # 相手の攻撃開始から8フレーム以内に同じボタンを1つだけ押すと成功。
    # 最初に押した攻撃ボタンが判定になる（連打・同時押しでは成功しない）
    _gaki_btn_map = {pygame.K_j: "J", pygame.K_k: "K", pygame.K_l: "L", pygame.K_u: "U",
                     pygame.K_i: "I", pygame.K_o: "O", pygame.K_m: "M", pygame.K_SPACE: "SPACE"}
    _pressed_btns = [_gaki_btn_map[k] for k in pressed_mash if k in _gaki_btn_map]
    for _b in _pressed_btns:
        gaki_last_press[_b] = gaki_frame
    if (player_char == "gray_hoodie" and gaki_threat_button and not gaki_threat_attempted
            and _pressed_btns and gaki_frame <= gaki_threat_deadline
            and intro_timer == 0 and cutin_timer == 0 and not game_over
            and player_sleep_timer == 0 and mur_grab_state == ""):
        gaki_threat_attempted = True
        if _pressed_btns == [gaki_threat_button]:
            _btn = gaki_threat_button
            gaki_threat_button = ""
            player_mirror_timer = max(player_mirror_timer, 140 if _btn in ("L", "SPACE") else 60)
            if gaki_threat_damage > 0:
                player_hp = min(player_max_hp(), player_hp + gaki_threat_damage)
                player_stun = 0; player_vx = 0; player_hit_heavy = False
                if player_hp > 0:
                    game_over = False
                gaki_threat_damage = 0
            gaki_register_success("player")
    # GAKIのU/I/O/M/SPACEは必殺技が無い代わりに捌きの構え（少し硬直）
    if (player_char == "gray_hoodie" and intro_timer == 0 and cutin_timer == 0 and not game_over
            and player_stun == 0 and attack_timer == 0 and on_ground and not guarding
            and any(b in _pressed_btns for b in ("U", "I", "O", "M", "SPACE"))):
        attack_timer = 14
        player_attack_total = 14
        player_attack_kind = "gaki_mirror"
        player_mirror_pose_timer = max(player_mirror_pose_timer, 14)
    # 敵GAKI: CPUは難易度で自動捌き、2P対戦ではP1の攻撃開始から8F以内にP2が同じボタンを押すと捌き成功
    _p2_btn_map = {P2_KEY_PUNCH: ("J",), P2_KEY_KICK: ("K",),
                   P2_KEY_PROJECTILE: ("L",), pygame.K_o: ("U",),
                   pygame.K_p: ("I",), P2_KEY_SPECIAL_O: ("O",),
                   pygame.K_SLASH: ("M",), pygame.K_RETURN: ("SPACE",),
                   pygame.K_KP_ENTER: ("SPACE",)}
    _p2_btns = [_p2_btn_map[k] for k in p2_pressed if k in _p2_btn_map]
    if (two_player and enemy_char == "gray_hoodie" and enemy_gaki_threat_button
            and not enemy_gaki_threat_attempted and _p2_btns
            and gaki_frame <= enemy_gaki_threat_deadline
            and intro_timer == 0 and cutin_timer == 0 and not game_over
            and enemy_sleep_timer == 0 and mur_grab_state == ""):
        enemy_gaki_threat_attempted = True
        if len(_p2_btns) == 1 and enemy_gaki_threat_button in _p2_btns[0]:
            _btn = enemy_gaki_threat_button
            enemy_gaki_threat_button = ""
            enemy_mirror_timer = max(enemy_mirror_timer, 140 if _btn in ("L", "SPACE") else 60)
            if enemy_gaki_threat_damage > 0:
                enemy_hp = min(enemy_max_hp(), enemy_hp + enemy_gaki_threat_damage)
                enemy_stun = 0; enemy_vx = 0; enemy_hit_heavy = False
                if enemy_hp > 0:
                    game_over = False
                enemy_gaki_threat_damage = 0
            gaki_register_success("enemy")
    if (enemy_char == "gray_hoodie" and not training and intro_timer == 0 and cutin_timer == 0
            and not game_over and enemy_stun == 0 and enemy_sleep_timer == 0
            and mur_grab_state == "" and enemy_mirror_cooldown == 0
            and len(_pressed_btns) == 1 and abs(enemy_x - player_x) <= 360
            and player_stun == 0 and player_sleep_timer == 0 and not guarding):
        _btn = _pressed_btns[0]
        _costs = {"blue_glasses": {"I": FLAG_COST, "SPACE": 100},
                  "white_tshirt": {"U": MUR_COST, "I": MUR_COST, "SPACE": 100},
                  "black_jacket": {"M": KOMAI_FIRE_COST, "SPACE": 100},
                  "beige_coat": {"U": GT_DRILL_COST, "O": GT_DROPKICK_COST},
                  "long_coat": {"U": KMR_LIGHTNING_COST, "SPACE": KMR_SUPER_MIN_GAUGE},
                  "blue_suit": {"U": 100, "I": 100},
                  "katana": {"U": KATSURAGI_MIKIRI_COST, "I": KATSURAGI_BAREHAND_COST, "SPACE": 100},
                  "spear": {"U": KBTIT_THROW_COST, "I": KBTIT_SPIN_COST, "O": 0, "SPACE": 100},
                  "gym": {"U": HIDESHI_BUSTER_COST}}
        _is_attack = False
        if _btn in ("J", "K"):
            _is_attack = attack_timer == 0
        elif _btn == "L":
            _is_attack = (attack_timer == 0 and not curry_active and not water_balls
                          and curry_cooldown == 0 and komai_charge_frames == 0 and not crouching)
        elif _btn in _costs.get(player_char, {}):
            _is_attack = (attack_timer == 0 and on_ground and not crouching
                          and super_gauge >= _costs[player_char][_btn]
                          and not (player_char == "blue_suit" and yaju_beast)
                          and not (player_char == "katana" and katsuragi_barehand)
                          and not (player_char == "spear" and kbtit_barehand and _btn in ("U", "I", "SPACE")))
        if _is_attack and two_player:
            enemy_gaki_threat_button = _btn
            enemy_gaki_threat_deadline = gaki_frame + GAKI_MIRROR_WINDOW
            enemy_gaki_threat_damage = 0
            enemy_gaki_threat_attempted = False
            if _p2_btns == [_btn] and enemy_sleep_timer == 0 and mur_grab_state == "":
                enemy_gaki_threat_button = ""
                enemy_mirror_timer = max(enemy_mirror_timer, 140 if _btn in ("L", "SPACE") else 60)
                gaki_register_success("enemy")
        elif _is_attack:
            _rate = {"EASY": 0.15, "NORMAL": 0.30, "HARD": 0.45,
                     "ONI": 0.60, "INSANE": 0.80, "BEAST": 0.95}[difficulty]
            if random.random() < _rate:
                enemy_mirror_timer = max(enemy_mirror_timer, 140 if _btn in ("L", "SPACE") else 60)
                enemy_mirror_cooldown = 45
                gaki_register_success("enemy")
    is_mur = (player_char == "white_tshirt")
    can_mur = is_mur and intro_timer == 0 and cutin_timer == 0 and not game_over and player_stun == 0 and (attack_timer == 0 or p1_cancel_ready) and on_ground and not crouching and mur_grab_state == ""
    if mur_grab_cooldown > 0:
        mur_grab_cooldown = mur_grab_cooldown - 1
    if enemy_mur_grab_cooldown > 0:
        enemy_mur_grab_cooldown = enemy_mur_grab_cooldown - 1
    if mur_pummel_timer > 0:
        mur_pummel_timer = mur_pummel_timer - 1
    if mur_barrier_timer > 0 and cutin_timer == 0:
        mur_barrier_timer = mur_barrier_timer - 1
    if enemy_mur_barrier_timer > 0 and cutin_timer == 0:
        enemy_mur_barrier_timer = enemy_mur_barrier_timer - 1
    if can_mur and pygame.K_u in pressed_mash and mur_grab_cooldown == 0 and not guarding and (training or super_gauge >= MUR_COST):
        if not training:
            super_gauge = super_gauge - MUR_COST
        mur_grab_startup = 18
        mur_grab_cooldown = 80
        attack_timer = 40
        player_attack_total = 40
        player_attack_kind = "mur_grab"
        skill_text = "つかみ！"
        skill_text_timer = 35
    if can_mur and pygame.K_i in pressed_mash and mur_sword_thrust_timer == 0 and not guarding and (training or super_gauge >= MUR_COST):
        if not training:
            super_gauge = super_gauge - MUR_COST
        mur_sword_thrust_timer = 42
        mur_sword_hit_done = False
        attack_timer = 42
        player_attack_total = 42
        player_attack_kind = "mur_sword"
        skill_text = "ぶち込んでやるぜ！"
        skill_text_timer = 60
        print("ぶち込んでやるぜ！ 腕から剣を生やして一振り")
    if can_mur and pygame.K_o in pressed_mash and mur_barrier_timer == 0 and not guarding and (training or super_gauge >= MUR_COST):
        if not training:
            super_gauge = super_gauge - MUR_COST
        mur_barrier_timer = 240
        attack_timer = 24
        player_attack_total = 24
        player_attack_kind = "mur_barrier"
        skill_text = "おっそうだな"
        skill_text_timer = 60
        print("おっそうだな 4秒間飛び道具無効")
    if can_mur and pygame.K_SPACE in pressed_mash and not guarding and (super_gauge >= 100 or training):
        super_gauge = 0
        cutin_timer = CUTIN_FRAMES
        cutin_owner = "player"
        attack_timer = 55
        player_attack_total = 55
        player_attack_kind = "mur_super"
        curry_pose_timer = 55
        skill_text = ""
        skill_text_timer = 0
        print("超必殺 嘘つけ絶対見てたゾ！")
    # --- KOMAI固有スキル (論理キー L長押しチャージ U:カウンター1/4 I:コーラ1/3 O:アーマー付与1/4 M:コマファイアー1/3 SPACE:ショルダータックル) ---
    # 一撃は重い(1.6倍)が発生・硬直が遅い。疲労MAXで息切れスタン3秒。飛び道具なし
    is_komai = (player_char == "black_jacket")
    can_komai = (is_komai and intro_timer == 0 and cutin_timer == 0 and not game_over and player_stun == 0
                 and (attack_timer == 0 or p1_cancel_ready) and on_ground and not crouching and mur_grab_state == ""
                 and komai_breathless_timer == 0 and komai_tackle_timer == 0 and komai_cola_timer == 0 and komai_fire_timer == 0)
    if komai_counter_cooldown > 0:
        komai_counter_cooldown = komai_counter_cooldown - 1
    if enemy_komai_counter_cooldown > 0:
        enemy_komai_counter_cooldown = enemy_komai_counter_cooldown - 1
    if komai_speed_timer > 0 and cutin_timer == 0:
        komai_speed_timer = komai_speed_timer - 1
    if enemy_komai_speed_timer > 0 and cutin_timer == 0:
        enemy_komai_speed_timer = enemy_komai_speed_timer - 1
    if komai_armor_timer > 0 and cutin_timer == 0:
        komai_armor_timer = komai_armor_timer - 1
    if enemy_komai_armor_timer > 0 and cutin_timer == 0:
        enemy_komai_armor_timer = enemy_komai_armor_timer - 1
    # コーラを飲み終わったら疲労回復＋3秒間攻撃速度アップ
    if komai_cola_timer > 0 and cutin_timer == 0:
        komai_cola_timer = komai_cola_timer - 1
        if komai_cola_timer == 0:
            komai_fatigue = 0.0
            komai_speed_timer = 180
            skill_text = "コーラ！ 疲労回復＆高速化"
            skill_text_timer = 70
            print("KOMAIコーラ！ 疲労回復、3秒間攻撃速度アップ")
    if enemy_komai_cola_timer > 0 and cutin_timer == 0:
        enemy_komai_cola_timer = enemy_komai_cola_timer - 1
        if enemy_komai_cola_timer == 0:
            enemy_komai_fatigue = 0.0
            enemy_komai_speed_timer = 180
            skill_text = "P2 コーラ！ 高速化"
            skill_text_timer = 70
            print("P2 KOMAIコーラ！ 疲労回復、高速化")
    # 入力: カウンター / コーラ / アーマー付与 / 超必殺
    if can_komai and komai_charge_frames == 0 and komai_charge_release_timer == 0 and not guarding:
        if pygame.K_m in pressed_mash and (training or super_gauge >= KOMAI_FIRE_COST):
            if not training:
                super_gauge = super_gauge - KOMAI_FIRE_COST
            komai_fire_timer = 75
            attack_timer = 75
            player_attack_total = 75
            player_attack_kind = "komai_fire"
            komai_fatigue = min(100.0, komai_fatigue + 6)
            skill_text = "コマファイアー！"
            skill_text_timer = 55
            print("KOMAIコマファイアー！ 口から火炎放射")
        elif pygame.K_u in pressed_mash and komai_counter_cooldown == 0 and (training or super_gauge >= KOMAI_COUNTER_COST):
            if not training:
                super_gauge = super_gauge - KOMAI_COUNTER_COST
            komai_counter_timer = 20
            komai_counter_cooldown = 70
            attack_timer = 26
            player_attack_total = 26
            player_attack_kind = "komai_counter"
            komai_fatigue = min(100.0, komai_fatigue + 2.5)
            skill_text = "カウンター構え！"
            skill_text_timer = 35
        elif pygame.K_i in pressed_mash and (training or super_gauge >= KOMAI_COLA_COST):
            if not training:
                super_gauge = super_gauge - KOMAI_COLA_COST
            komai_cola_timer = 45
            attack_timer = 45
            player_attack_total = 45
            player_attack_kind = "komai_cola"
            skill_text = "コーラを飲む…"
            skill_text_timer = 45
        elif pygame.K_o in pressed_mash and komai_armor_timer == 0 and (training or super_gauge >= KOMAI_ARMOR_COST):
            if not training:
                super_gauge = super_gauge - KOMAI_ARMOR_COST
            komai_armor_timer = KOMAI_ARMOR_FRAMES
            attack_timer = 20
            player_attack_total = 20
            player_attack_kind = "komai_armor"
            komai_fatigue = min(100.0, komai_fatigue + 2.5)
            skill_text = "スーパーアーマー付与！ 5秒"
            skill_text_timer = 70
            print("KOMAIスーパーアーマー付与！ 全ての攻撃でひるまない")
        elif pygame.K_SPACE in pressed_mash and (super_gauge >= 100 or training):
            super_gauge = 0
            cutin_timer = CUTIN_FRAMES
            cutin_owner = "player"
            attack_timer = 55
            player_attack_total = 55
            player_attack_kind = "komai_super"
            skill_text = ""
            skill_text_timer = 0
            print("超必殺 ショルダータックル！")
    # H長押しチャージ（飛び道具の代わり）。通常はチャージ中被弾で中断するが、アーマー付与中は中断しない
    if is_komai and intro_timer == 0 and cutin_timer == 0 and not game_over and mur_grab_state == "":
        if (p1_projectile_held and komai_charge_release_timer == 0 and komai_breathless_timer == 0
                and komai_tackle_timer == 0 and komai_cola_timer == 0 and player_stun == 0
                and player_sleep_timer == 0
                and on_ground and not keys[pygame.K_x] and not keys[pygame.K_s]
                and (attack_timer == 0 or komai_charge_frames > 0 or p1_cancel_ready)):
            if p1_cancel_ready and komai_charge_frames == 0:
                consume_combo_cancel(p1_route)
            komai_charge_frames = min(KOMAI_CHARGE_MAX, komai_charge_frames + 1)
            attack_timer = max(attack_timer, 2)
            player_attack_total = max(player_attack_total, 2)
            player_attack_kind = "komai_charge"
            keys_l_released = komai_charge_frames >= KOMAI_CHARGE_MAX
        else:
            # 飛び道具キー修正: スタン/睡眠/しゃがみ/ガード/空中など動けない状態で
            # キーを離してもチャージアタックは出ない。溜めた分も消える（溜め置き防止）。
            # KOMAIに飛び道具はなく、このキーはチャージ専用。
            _komai_can_release = (player_stun == 0 and player_sleep_timer == 0 and on_ground
                                  and not keys[pygame.K_x] and not keys[pygame.K_s]
                                  and komai_breathless_timer == 0 and komai_tackle_timer == 0
                                  and komai_cola_timer == 0
                                  and (attack_timer == 0 or player_attack_kind == "komai_charge"))
            keys_l_released = not p1_projectile_held and _komai_can_release
            if komai_charge_frames > 0 and not _komai_can_release:
                komai_charge_frames = 0
                print("KOMAIチャージ消滅（動けない状態のため）")
        if komai_charge_frames > 0 and keys_l_released:
            # 放つ: チャージ量で威力アップ、スーパーアーマー付きガード貫通
            komai_charge_damage = int(round(18 + komai_charge_frames * 0.45))
            komai_fatigue = min(100.0, komai_fatigue + 4 + komai_charge_frames / 14)
            komai_charge_frames = 0
            komai_charge_release_timer = 20
            komai_charge_hit_done = False
            attack_timer = 30
            player_attack_total = 30
            player_attack_kind = "komai_charge_release"
            skill_text = "チャージアタック！"
            skill_text_timer = 45
            print("KOMAIチャージアタック！ 威力", komai_charge_damage)
    if is_komai and komai_charge_frames > 0 and (mur_grab_state != "" or game_over):
        komai_charge_frames = 0
        print("KOMAIチャージ消滅（つかみ/試合終了）")
    if komai_charge_release_timer > 0 and cutin_timer == 0:
        komai_charge_release_timer = komai_charge_release_timer - 1
        player_x = max(0, min(750, player_x + 3 * facing))  # 踏み込み
        if komai_charge_release_timer == 12 and not komai_charge_hit_done and not game_over:
            komai_charge_hit_done = True
            charge_rect = pygame.Rect(player_x + 45 if facing == 1 else player_x - 50, player_y - 10, 95, 95)
            if charge_rect.colliderect(enemy_rect):
                # ガード貫通（ジャストガード相当なし）。敵カウンター中は後処理で返される
                enemy_hp = max(0, enemy_hp - komai_charge_damage)
                enemy_vx = 10 * facing
                enemy_velocity_y = -7
                enemy_on_ground = False
                enemy_stun = 30
                enemy_hit_heavy = True
                hitstop = 7
                shake = max(shake, 7)
                spawn_clash_effect(enemy_x + 25, enemy_y + 35)
                print("チャージアタック命中！ P2 HP:", enemy_hp)
                if enemy_hp <= 0:
                    game_over = True
                    print("K.O.!")
    if enemy_komai_charge_release_timer > 0 and cutin_timer == 0:
        enemy_komai_charge_release_timer = enemy_komai_charge_release_timer - 1
        edir = -facing
        enemy_x = max(0, min(750, enemy_x + 3 * edir))
        if enemy_komai_charge_release_timer == 12 and not enemy_komai_charge_hit_done and not game_over:
            enemy_komai_charge_hit_done = True
            charge_rect = pygame.Rect(enemy_x + 45 if edir == 1 else enemy_x - 50, enemy_y - 10, 95, 95)
            if charge_rect.colliderect(player_rect):
                parried = try_parry()
                if parried or (just_guard and guarding):
                    print("P2チャージアタックを無効化！")
                else:
                    player_hp = max(0, player_hp - enemy_komai_charge_damage)
                    player_vx = 10 * edir
                    velocity_y = -7
                    on_ground = False
                    player_stun = 30
                    player_hit_heavy = True
                    if guarding:
                        player_guard_hit_timer = 12
                    hitstop = 7
                    shake = max(shake, 7)
                    spawn_clash_effect(player_x + 25, player_y + 35)
                    print("P2チャージアタック命中（ガード貫通）！ P1 HP:", player_hp)
                    if player_hp <= 0:
                        player_hp = 0
                        game_over = True
                        print("P1 K.O.!")
    # コマファイアー: 口から火炎放射（発生15F、持続中多段ヒット。炎で飛び道具も消す）
    if komai_fire_timer > 0 and cutin_timer == 0 and not game_over:
        komai_fire_timer = komai_fire_timer - 1
        if 20 <= komai_fire_timer <= 60 and komai_fire_timer % 9 == 0:
            fire_rect = pygame.Rect(player_x + 45 if facing == 1 else player_x - 245, player_y - 25, 250, 85)
            if fire_rect.colliderect(enemy_rect):
                enemy_guarded = (two_player and p2_guarding) or ((not training) and random.randint(1,100) <= params[difficulty]["guard"])
                dmg = 1 if enemy_guarded else 6
                enemy_hp = max(0, enemy_hp - dmg)
                enemy_vx = 2.5 * facing
                enemy_stun = max(enemy_stun, 7 if enemy_guarded else 13)
                enemy_hit_heavy = False
                if enemy_guarded:
                    enemy_guard_timer = 8
                hitstop = max(hitstop, 2)
                shake = max(shake, 3)
                spawn_clash_effect(enemy_x + 25, enemy_y + 25)
                print("コマファイアー命中！ P2 HP:", enemy_hp)
                if enemy_hp <= 0:
                    game_over = True
                    print("K.O.!")
    if enemy_komai_fire_timer > 0 and cutin_timer == 0 and not game_over:
        enemy_komai_fire_timer = enemy_komai_fire_timer - 1
        if 20 <= enemy_komai_fire_timer <= 60 and enemy_komai_fire_timer % 9 == 0:
            edir = -facing
            fire_rect = pygame.Rect(enemy_x + 45 if edir == 1 else enemy_x - 245, enemy_y - 25, 250, 85)
            if fire_rect.colliderect(player_rect):
                parried = try_parry()
                blocked = guarding
                dmg = 0 if parried or (just_guard and blocked) else (1 if blocked else 6)
                player_hp = max(0, player_hp - dmg)
                player_vx = 0 if parried else 2.5 * edir
                player_stun = 0 if parried or blocked else max(player_stun, 13)
                player_hit_heavy = False
                if blocked and not parried:
                    player_guard_hit_timer = 8
                hitstop = max(hitstop, 2)
                shake = max(shake, 3)
                spawn_clash_effect(player_x + 25, player_y + 25)
                print("P2コマファイアー命中！ P1 HP:", player_hp)
                if player_hp <= 0:
                    player_hp = 0
                    game_over = True
                    print("P1 K.O.!")
    # ショルダータックル: 走るほど威力アップ。直撃で止まる。外れて壁にぶつかると0.5倍の範囲ダメージ
    if komai_tackle_timer > 0 and cutin_timer == 0 and not game_over:
        komai_tackle_timer = komai_tackle_timer - 1
        step = 11 * komai_tackle_dir
        player_x = player_x + step
        komai_tackle_distance = komai_tackle_distance + abs(step)
        tackle_dmg = int(round(min(72, 25 + komai_tackle_distance * 0.085)))
        hit_wall = (komai_tackle_dir == 1 and player_x >= 750) or (komai_tackle_dir == -1 and player_x <= 0)
        player_x = max(0, min(750, player_x))
        # 判定は低め。タイミングよくジャンプすれば頭上を越えられる
        tackle_rect = pygame.Rect(player_x + 35 if komai_tackle_dir == 1 else player_x - 45, 318, 80, 64)
        if not komai_tackle_hit_done and tackle_rect.colliderect(enemy_rect):
            komai_tackle_hit_done = True
            komai_tackle_timer = 0
            attack_timer = 35
            player_attack_total = 35
            player_attack_kind = "komai_tackle"
            enemy_hp = max(0, enemy_hp - tackle_dmg)
            enemy_vx = 13 * komai_tackle_dir
            enemy_velocity_y = -9
            enemy_on_ground = False
            enemy_stun = 36
            enemy_hit_heavy = True
            hitstop = 9
            shake = 9
            spawn_clash_effect(enemy_x + 25, enemy_y + 35)
            skill_text = f"ショルダータックル {tackle_dmg}！"
            skill_text_timer = 70
            print("ショルダータックル命中！ 走行", int(komai_tackle_distance), "威力", tackle_dmg, "P2 HP:", enemy_hp)
            if enemy_hp <= 0:
                game_over = True
                print("K.O.!")
        elif hit_wall:
            komai_tackle_timer = 0
            attack_timer = 45
            player_attack_total = 45
            player_attack_kind = "komai_tackle"
            aoe_dmg = int(round(tackle_dmg * 0.5))
            shake = 10
            hitstop = 6
            spawn_clash_effect(player_x + 25, 345)
            skill_text = "壁に激突！"
            skill_text_timer = 60
            print("ショルダータックル壁激突！ 範囲威力", aoe_dmg)
            if abs(enemy_x - player_x) <= 200 and enemy_y > 235:
                enemy_hp = max(0, enemy_hp - aoe_dmg)
                enemy_vx = -8 * komai_tackle_dir
                enemy_velocity_y = -7
                enemy_on_ground = False
                enemy_stun = 28
                enemy_hit_heavy = True
                print("壁激突の範囲ダメージ！ P2 HP:", enemy_hp)
                if enemy_hp <= 0:
                    game_over = True
                    print("K.O.!")
        elif komai_tackle_timer == 0:
            attack_timer = 30
            player_attack_total = 30
            player_attack_kind = "komai_tackle"
    if enemy_komai_tackle_timer > 0 and cutin_timer == 0 and not game_over:
        enemy_komai_tackle_timer = enemy_komai_tackle_timer - 1
        step = 11 * enemy_komai_tackle_dir
        enemy_x = enemy_x + step
        enemy_komai_tackle_distance = enemy_komai_tackle_distance + abs(step)
        tackle_dmg = int(round(min(72, 25 + enemy_komai_tackle_distance * 0.085)))
        hit_wall = (enemy_komai_tackle_dir == 1 and enemy_x >= 750) or (enemy_komai_tackle_dir == -1 and enemy_x <= 0)
        enemy_x = max(0, min(750, enemy_x))
        tackle_rect = pygame.Rect(enemy_x + 35 if enemy_komai_tackle_dir == 1 else enemy_x - 45, 318, 80, 64)
        if not enemy_komai_tackle_hit_done and tackle_rect.colliderect(player_rect):
            enemy_komai_tackle_hit_done = True
            enemy_komai_tackle_timer = 0
            parried = try_parry()
            if parried or (just_guard and guarding):
                print("P2ショルダータックルを無効化！")
            else:
                player_hp = max(0, player_hp - tackle_dmg)
                player_vx = 13 * enemy_komai_tackle_dir
                velocity_y = -9
                on_ground = False
                player_stun = 36
                player_hit_heavy = True
                if guarding:
                    player_guard_hit_timer = 14
                hitstop = 9
                shake = 9
                spawn_clash_effect(player_x + 25, player_y + 35)
                skill_text = f"P2 ショルダータックル {tackle_dmg}！"
                skill_text_timer = 70
                print("P2ショルダータックル命中！ 威力", tackle_dmg, "P1 HP:", player_hp)
                if player_hp <= 0:
                    player_hp = 0
                    game_over = True
                    print("P1 K.O.!")
        elif hit_wall:
            enemy_komai_tackle_timer = 0
            aoe_dmg = int(round(tackle_dmg * 0.5))
            shake = 10
            hitstop = 6
            spawn_clash_effect(enemy_x + 25, 345)
            skill_text = "P2 壁に激突！"
            skill_text_timer = 60
            print("P2ショルダータックル壁激突！ 範囲威力", aoe_dmg)
            if abs(player_x - enemy_x) <= 200 and player_y > 235:
                parried = try_parry()
                if not parried and not (just_guard and guarding):
                    player_hp = max(0, player_hp - aoe_dmg)
                    player_vx = -8 * enemy_komai_tackle_dir
                    velocity_y = -7
                    on_ground = False
                    player_stun = 28
                    player_hit_heavy = True
                    print("P2壁激突の範囲ダメージ！ P1 HP:", player_hp)
                    if player_hp <= 0:
                        player_hp = 0
                        game_over = True
                        print("P1 K.O.!")
        elif enemy_komai_tackle_timer == 0:
            enemy_skill_cooldown = max(enemy_skill_cooldown, 60)
    # 疲労: 攻撃していない間は少しずつ回復。MAXで息切れスタン3秒
    if is_komai and not game_over and cutin_timer == 0:
        if attack_timer == 0 and komai_charge_frames == 0 and komai_tackle_timer == 0 and komai_breathless_timer == 0:
            komai_fatigue = max(0.0, komai_fatigue - 0.045)
        if komai_fatigue >= 100 and komai_breathless_timer == 0 and komai_tackle_timer == 0 and komai_cola_timer == 0:
            komai_breathless_timer = 180
            komai_fatigue = 30.0
            komai_charge_frames = 0
            komai_charge_release_timer = 0
            attack_timer = 0
            player_stun = max(player_stun, 180)
            skill_text = "息切れ…！"
            skill_text_timer = 90
            print("KOMAI息切れ！ 3秒スタン")
    if enemy_char == "black_jacket" and not game_over and cutin_timer == 0:
        if enemy_komai_charge_frames == 0 and enemy_komai_tackle_timer == 0 and enemy_komai_breathless_timer == 0 and enemy_stun == 0:
            enemy_komai_fatigue = max(0.0, enemy_komai_fatigue - 0.045)
        if enemy_komai_fatigue >= 100 and enemy_komai_breathless_timer == 0 and enemy_komai_tackle_timer == 0 and enemy_komai_cola_timer == 0:
            enemy_komai_breathless_timer = 180
            enemy_komai_fatigue = 30.0
            enemy_komai_charge_frames = 0
            enemy_komai_charge_release_timer = 0
            enemy_stun = max(enemy_stun, 180)
            skill_text = "P2 息切れ…！"
            skill_text_timer = 90
            print("P2 KOMAI息切れ！ 3秒スタン")
    if komai_breathless_timer > 0 and cutin_timer == 0:
        komai_breathless_timer = komai_breathless_timer - 1
        player_stun = max(player_stun, 2)
    if enemy_komai_breathless_timer > 0 and cutin_timer == 0:
        enemy_komai_breathless_timer = enemy_komai_breathless_timer - 1
        enemy_stun = max(enemy_stun, 2)
    # カウンター構えの残り時間
    frame_player_counter = (is_komai and komai_counter_timer > 0) or (player_char == "long_coat" and kmr_counter_timer > 0)
    frame_enemy_counter = ((enemy_char == "black_jacket" and enemy_komai_counter_timer > 0)
                           or (enemy_char == "long_coat" and enemy_kmr_counter_timer > 0))
    if komai_counter_timer > 0 and cutin_timer == 0:
        komai_counter_timer = komai_counter_timer - 1
    if enemy_komai_counter_timer > 0 and cutin_timer == 0:
        enemy_komai_counter_timer = enemy_komai_counter_timer - 1
    if kmr_counter_timer > 0 and cutin_timer == 0:
        kmr_counter_timer = kmr_counter_timer - 1
    if enemy_kmr_counter_timer > 0 and cutin_timer == 0:
        enemy_kmr_counter_timer = enemy_kmr_counter_timer - 1
    # スーパーアーマー有効判定（強攻撃中／チャージ放出中／タックル中／付与中は常時）
    # 付与中は待機・移動・ジャンプ・しゃがみ・チャージ中でも全ての攻撃でひるまない
    frame_player_armor = is_komai and (
        komai_armor_timer > 0
        or komai_charge_release_timer > 0 or komai_tackle_timer > 0
        or (attack_timer > 0 and player_attack_kind in ("heavy_punch", "heavy_kick")))
    frame_enemy_armor = enemy_char == "black_jacket" and (
        enemy_komai_armor_timer > 0
        or enemy_komai_charge_release_timer > 0 or enemy_komai_tackle_timer > 0
        or enemy_komai_counter_timer > 0
        or (enemy_attack_kind in ("heavy_punch", "heavy_kick")
            and (enemy_timer >= max(0, params[difficulty]["interval"] - 18)
                 or (two_player and p2_attack_timer > 0))))
    frame_player_charging = is_komai and komai_charge_frames > 0
    frame_enemy_charging = enemy_char == "black_jacket" and enemy_komai_charge_frames > 0
    # 敵KOMAI AI: 疲労でコーラ / アーマー付与 / カウンター / チャージ / ゲージMAXでショルダータックル
    if (enemy_char == "black_jacket" and intro_timer == 0 and cutin_timer == 0 and not training and not two_player
            and not game_over and enemy_stun == 0 and enemy_on_ground and not enemy_crouching
            and mur_grab_state == "" and enemy_komai_breathless_timer == 0
            and enemy_komai_charge_frames == 0 and enemy_komai_charge_release_timer == 0
            and enemy_komai_cola_timer == 0 and enemy_komai_tackle_timer == 0 and enemy_komai_fire_timer == 0
            and enemy_komai_counter_timer == 0 and enemy_skill_cooldown == 0):
        skill_chance = {"EASY":0.35,"NORMAL":0.55,"HARD":0.8,"ONI":1.1,"INSANE":1.6,"BEAST":2.2}[difficulty]
        dist = abs(enemy_x - player_x)
        player_attacking = attack_timer > 0 or komai_charge_frames > 0 or komai_tackle_timer > 0
        if enemy_super_gauge >= 100 and dist > 170 and random.random() < 0.030 * skill_chance:
            enemy_super_gauge = 0
            cutin_timer = CUTIN_FRAMES
            cutin_owner = "enemy"
            enemy_skill_cooldown = 260
            skill_text = ""
            skill_text_timer = 0
            print("P2超必殺 ショルダータックル！")
        elif enemy_komai_fatigue >= 40 and KOMAI_COLA_COST <= enemy_super_gauge < 100 and random.random() < 0.020 * skill_chance:
            enemy_super_gauge = enemy_super_gauge - KOMAI_COLA_COST
            enemy_komai_cola_timer = 45
            enemy_skill_cooldown = 150
            skill_text = "P2 コーラを飲む…"
            skill_text_timer = 45
            print("P2 KOMAIコーラ！")
        elif (player_attacking and dist < 170 and enemy_komai_counter_cooldown == 0
                and KOMAI_COUNTER_COST <= enemy_super_gauge < 100 and random.random() < 0.025 * skill_chance):
            enemy_super_gauge = enemy_super_gauge - KOMAI_COUNTER_COST
            enemy_komai_counter_timer = 20
            enemy_komai_counter_cooldown = 90
            enemy_komai_fatigue = min(100.0, enemy_komai_fatigue + 2.5)
            enemy_skill_cooldown = 70
            skill_text = "P2 カウンター構え！"
            skill_text_timer = 35
            print("P2 KOMAIカウンター構え！")
        elif (enemy_komai_armor_timer == 0 and KOMAI_ARMOR_COST <= enemy_super_gauge < 100
                and dist > 150 and random.random() < 0.008 * skill_chance):
            enemy_super_gauge = enemy_super_gauge - KOMAI_ARMOR_COST
            enemy_komai_armor_timer = KOMAI_ARMOR_FRAMES
            enemy_komai_fatigue = min(100.0, enemy_komai_fatigue + 2.5)
            enemy_skill_cooldown = 170
            skill_text = "P2 スーパーアーマー付与！"
            skill_text_timer = 70
            print("P2 KOMAIスーパーアーマー付与！")
        elif 110 <= dist <= 310 and KOMAI_FIRE_COST <= enemy_super_gauge < 100 and random.random() < 0.016 * skill_chance:
            enemy_super_gauge = enemy_super_gauge - KOMAI_FIRE_COST
            enemy_komai_fire_timer = 75
            enemy_komai_fatigue = min(100.0, enemy_komai_fatigue + 6)
            enemy_skill_cooldown = 130
            skill_text = "P2 コマファイアー！"
            skill_text_timer = 55
            print("P2 KOMAIコマファイアー！")
        elif dist > 190 and random.random() < 0.010 * skill_chance:
            # 飛び道具の代わりにLチャージ（溜めて放つ）
            enemy_komai_charge_frames = 1
            enemy_komai_charge_target = random.randint(40, 85)
            enemy_skill_cooldown = 90
            skill_text = "P2 チャージ中…"
            skill_text_timer = 40
    # 敵KOMAIのチャージ進行（被弾で中断するのは後処理）
    if (enemy_char == "black_jacket" and enemy_komai_charge_frames > 0 and not two_player
            and (enemy_stun > 0 or enemy_sleep_timer > 0 or mur_grab_state != "" or game_over)):
        # スタン/睡眠/つかみ中はチャージが進まず、溜めた分も消える（アーマー付与中は怯まないので続く）
        enemy_komai_charge_frames = 0
        print("P2 KOMAIチャージ消滅（動けない状態のため）")
    if enemy_char == "black_jacket" and enemy_komai_charge_frames > 0 and cutin_timer == 0 and not game_over and not two_player:
        enemy_komai_charge_frames = enemy_komai_charge_frames + 1
        if enemy_komai_charge_frames >= enemy_komai_charge_target:
            enemy_komai_charge_damage = int(round(18 + enemy_komai_charge_frames * 0.45))
            enemy_komai_fatigue = min(100.0, enemy_komai_fatigue + 4 + enemy_komai_charge_frames / 14)
            enemy_komai_charge_frames = 0
            enemy_komai_charge_release_timer = 20
            enemy_komai_charge_hit_done = False
            skill_text = "P2 チャージアタック！"
            skill_text_timer = 45
            print("P2 KOMAIチャージアタック！ 威力", enemy_komai_charge_damage)
    frame_enemy_counter = ((enemy_char == "black_jacket" and enemy_komai_counter_timer > 0)
                           or (enemy_char == "long_coat" and enemy_kmr_counter_timer > 0))
    frame_enemy_charging = enemy_char == "black_jacket" and enemy_komai_charge_frames > 0
    if enemy_char == "black_jacket" and (enemy_komai_counter_timer > 0 or enemy_komai_armor_timer > 0):
        # AIがこのフレームに付与／構えた場合も、そのフレームから有効にする
        frame_enemy_armor = True
    # --- GT固有スキル (R:GTドリル1/5 T:ドラム1/4 Y:ドロップキック1/4 SPACE:影分身) ---
    # 攻撃速度が糞速い代わり全技で相手が怯まない。GT自身は被弾で怯む。HP205と少なめ
    is_gt = (player_char == "beige_coat")
    can_gt = (is_gt and intro_timer == 0 and cutin_timer == 0 and not game_over and player_stun == 0
              and (attack_timer == 0 or p1_cancel_ready) and on_ground and not crouching and mur_grab_state == "" and not gt_busy and not kmr_busy)
    if can_gt and not guarding:
        if pygame.K_u in pressed_mash and (training or super_gauge >= GT_DRILL_COST):
            if not training:
                super_gauge = super_gauge - GT_DRILL_COST
            gt_drill_timer = 38
            gt_drill_dir = facing
            gt_drill_hit_done = False
            attack_timer = 42
            player_attack_total = 42
            player_attack_kind = "gt_drill"
            skill_text = "GTドリル！"
            skill_text_timer = 40
            print("GTドリル！ 回転しながら突っ込む")
        elif pygame.K_i in pressed_mash and (training or super_gauge >= GT_DRUM_COST):
            if not training:
                super_gauge = super_gauge - GT_DRUM_COST
            gt_drum_timer = 48
            attack_timer = 48
            player_attack_total = 48
            player_attack_kind = "gt_drum"
            skill_text = "ドラム！"
            skill_text_timer = 45
            print("GTドラム！ HP5%回復")
        elif pygame.K_o in pressed_mash and (training or super_gauge >= GT_DROPKICK_COST):
            if not training:
                super_gauge = super_gauge - GT_DROPKICK_COST
            gt_dropkick_timer = 34
            gt_dropkick_dir = facing
            gt_dropkick_hit_done = False
            velocity_y = -9
            on_ground = False
            attack_timer = 40
            player_attack_total = 40
            player_attack_kind = "gt_dropkick"
            skill_text = "ドロップキック！"
            skill_text_timer = 45
            print("GTドロップキック！")
        elif pygame.K_SPACE in pressed_mash and (super_gauge >= 100 or training):
            super_gauge = 0
            cutin_timer = CUTIN_FRAMES
            cutin_owner = "player"
            attack_timer = 55
            player_attack_total = 55
            player_attack_kind = "gt_super"
            skill_text = ""
            skill_text_timer = 0
            print("超必殺 影分身！")
    # GTドリル: 回転しながら突っ込む（火力18。相手は怯まない）
    if gt_drill_timer > 0 and cutin_timer == 0 and not game_over:
        gt_drill_timer = gt_drill_timer - 1
        player_x = max(0, min(750, player_x + 11 * gt_drill_dir))
        player_y = 300
        velocity_y = 0
        on_ground = True
        if not gt_drill_hit_done:
            drill_rect = pygame.Rect(player_x + 40 if gt_drill_dir == 1 else player_x - 75, player_y - 20, 85, 95)
            if drill_rect.colliderect(enemy_rect):
                gt_drill_hit_done = True
                gt_drill_timer = 0
                attack_timer = max(attack_timer, 18)
                player_attack_total = max(player_attack_total, 18)
                enemy_guarded = (two_player and p2_guarding) or ((not training) and random.randint(1,100) <= params[difficulty]["guard"] and (enemy_timer < params[difficulty]["interval"] - 10 or difficulty in ("INSANE","BEAST")))
                enemy_hp = max(0, enemy_hp - player_damage(5 if enemy_guarded else 18))
                enemy_vx = (2 if enemy_guarded else 7) * gt_drill_dir
                enemy_stun = 0 if enemy_guarded or enemy_char == "black_jacket" else enemy_stun  # GTの攻撃では相手が怯まない（KOMAIは一切怯まない）
                enemy_hit_heavy = False
                if enemy_guarded:
                    enemy_guard_timer = 10
                hitstop = 4
                shake = max(shake, 4)
                spawn_clash_effect(enemy_x + 25, enemy_y + 30)
                print("GTドリル命中！ P2 HP:", enemy_hp)
                if enemy_hp <= 0:
                    game_over = True
                    print("K.O.!")
    if enemy_gt_drill_timer > 0 and cutin_timer == 0 and not game_over:
        enemy_gt_drill_timer = enemy_gt_drill_timer - 1
        enemy_x = max(0, min(750, enemy_x + 11 * enemy_gt_drill_dir))
        enemy_y = 300
        enemy_velocity_y = 0
        enemy_on_ground = True
        if not enemy_gt_drill_hit_done:
            drill_rect = pygame.Rect(enemy_x + 40 if enemy_gt_drill_dir == 1 else enemy_x - 75, enemy_y - 20, 85, 95)
            if drill_rect.colliderect(player_rect):
                enemy_gt_drill_hit_done = True
                enemy_gt_drill_timer = 0
                enemy_skill_cooldown = max(enemy_skill_cooldown, 50)
                parried = try_parry()
                blocked = guarding
                dmg = 0 if parried or (just_guard and blocked) else enemy_damage(5 if blocked else 18)
                player_hp = max(0, player_hp - dmg)
                player_vx = 0 if parried else (2 if blocked else 7) * enemy_gt_drill_dir
                player_stun = 0 if parried or blocked or player_char == "black_jacket" else player_stun  # GTの攻撃では相手が怯まない（KOMAIは一切怯まない）
                player_hit_heavy = False
                if blocked and not parried:
                    player_guard_hit_timer = 10
                hitstop = 4
                shake = max(shake, 4)
                spawn_clash_effect(player_x + 25, player_y + 30)
                print("P2 GTドリル命中！ P1 HP:", player_hp)
                if player_hp <= 0:
                    game_over = True
                    print("P1 K.O.!")
    # ドラム: 叩き終わるとHP5%回復
    if gt_drum_timer > 0 and cutin_timer == 0:
        gt_drum_timer = gt_drum_timer - 1
        if gt_drum_timer == 0 and not game_over:
            heal = int(round(max_hp_for(player_char) * 0.05))
            player_hp = min(max_hp_for(player_char), player_hp + heal)
            skill_text = f"ドラム回復 +{heal}！"
            skill_text_timer = 55
            print("GTドラム回復！ +", heal, "P1 HP:", player_hp)
    if enemy_gt_drum_timer > 0 and cutin_timer == 0:
        enemy_gt_drum_timer = enemy_gt_drum_timer - 1
        if enemy_gt_drum_timer == 0 and not game_over:
            heal = int(round(max_hp_for(enemy_char) * 0.05))
            enemy_hp = min(max_hp_for(enemy_char), enemy_hp + heal)
            skill_text = f"P2 ドラム回復 +{heal}！"
            skill_text_timer = 55
            print("P2 GTドラム回復！ +", heal, "P2 HP:", enemy_hp)
    # ドロップキック: 両足で蹴って相手が吹っ飛んで転ぶ（ダウン。KOMAIだけ吹っ飛ばず転ばない。火力18）
    if gt_dropkick_timer > 0 and cutin_timer == 0 and not game_over:
        gt_dropkick_timer = gt_dropkick_timer - 1
        player_x = max(0, min(750, player_x + 11 * gt_dropkick_dir))
        if not gt_dropkick_hit_done and gt_dropkick_timer <= 31:
            kick_rect2 = pygame.Rect(player_x + 45 if gt_dropkick_dir == 1 else player_x - 95, player_y + 5, 95, 75)
            if kick_rect2.colliderect(enemy_rect):
                gt_dropkick_hit_done = True
                gt_dropkick_timer = min(gt_dropkick_timer, 8)
                player_vx = -5 * gt_dropkick_dir
                enemy_guarded = (two_player and p2_guarding) or ((not training) and random.randint(1,100) <= params[difficulty]["guard"] and (enemy_timer < params[difficulty]["interval"] - 10 or difficulty in ("INSANE","BEAST")))
                enemy_hp = max(0, enemy_hp - player_damage(4 if enemy_guarded else 18))
                if enemy_guarded:
                    enemy_vx = 3 * gt_dropkick_dir
                    enemy_stun = 0
                    enemy_guard_timer = 12
                elif enemy_char == "black_jacket":
                    # KOMAIは吹っ飛ばないし怯まない
                    enemy_vx = 3 * gt_dropkick_dir
                    enemy_stun = 0
                    enemy_hit_heavy = False
                else:
                    # 吹っ飛んで転ぶ（ダウン）。着地後はkoポーズで起き上がるまで行動不可
                    enemy_vx = 14 * gt_dropkick_dir
                    enemy_velocity_y = -8
                    enemy_on_ground = False
                    enemy_down_timer = 75
                    enemy_stun = max(enemy_stun, 75)
                    enemy_hit_heavy = True
                hitstop = 6
                shake = max(shake, 6)
                spawn_clash_effect(enemy_x + 25, enemy_y + 30)
                print("ドロップキック命中！ P2 HP:", enemy_hp)
                if enemy_hp <= 0:
                    game_over = True
                    print("K.O.!")
        if on_ground and gt_dropkick_timer < 28:
            gt_dropkick_timer = 0
    if enemy_gt_dropkick_timer > 0 and cutin_timer == 0 and not game_over:
        enemy_gt_dropkick_timer = enemy_gt_dropkick_timer - 1
        enemy_x = max(0, min(750, enemy_x + 11 * enemy_gt_dropkick_dir))
        if not enemy_gt_dropkick_hit_done and enemy_gt_dropkick_timer <= 31:
            kick_rect2 = pygame.Rect(enemy_x + 45 if enemy_gt_dropkick_dir == 1 else enemy_x - 95, enemy_y + 5, 95, 75)
            if kick_rect2.colliderect(player_rect):
                enemy_gt_dropkick_hit_done = True
                enemy_gt_dropkick_timer = min(enemy_gt_dropkick_timer, 8)
                enemy_vx = -5 * enemy_gt_dropkick_dir
                parried = try_parry()
                blocked = guarding
                dmg = 0 if parried or (just_guard and blocked) else enemy_damage(4 if blocked else 18)
                player_hp = max(0, player_hp - dmg)
                if parried or blocked:
                    player_vx = 0 if parried else 3 * enemy_gt_dropkick_dir
                    player_stun = 0
                    if blocked and not parried:
                        player_guard_hit_timer = 12
                elif player_char == "black_jacket":
                    # KOMAIは吹っ飛ばないし怯まない
                    player_vx = 3 * enemy_gt_dropkick_dir
                    player_stun = 0
                    player_hit_heavy = False
                else:
                    # 吹っ飛んで転ぶ（ダウン）。着地後はkoポーズで起き上がるまで行動不可
                    player_vx = 14 * enemy_gt_dropkick_dir
                    velocity_y = -8
                    on_ground = False
                    player_down_timer = 75
                    player_stun = max(player_stun, 75)
                    player_hit_heavy = True
                hitstop = 6
                shake = max(shake, 6)
                spawn_clash_effect(player_x + 25, player_y + 30)
                print("P2ドロップキック命中！ P1 HP:", player_hp)
                if player_hp <= 0:
                    game_over = True
                    print("P1 K.O.!")
        if enemy_on_ground and enemy_gt_dropkick_timer < 28:
            enemy_gt_dropkick_timer = 0
    if gt_clone_pose_timer > 0 and cutin_timer == 0:
        gt_clone_pose_timer = gt_clone_pose_timer - 1
    if enemy_gt_clone_pose_timer > 0 and cutin_timer == 0:
        enemy_gt_clone_pose_timer = enemy_gt_clone_pose_timer - 1
    for _smoke in gt_smoke[:]:
        _smoke[2] = _smoke[2] - 1
        if _smoke[2] <= 0:
            gt_smoke.remove(_smoke)
    # 敵GT AI: 遠距離ドラム回復 / 中距離ドリル・ドロップキック / ゲージMAXで影分身
    if (enemy_char == "beige_coat" and intro_timer == 0 and cutin_timer == 0 and not training and not two_player
            and not game_over and enemy_stun == 0 and enemy_on_ground and not enemy_crouching
            and mur_grab_state == "" and not enemy_gt_busy and not enemy_kmr_busy and enemy_skill_cooldown == 0):
        skill_chance = {"EASY":0.35,"NORMAL":0.55,"HARD":0.8,"ONI":1.1,"INSANE":1.6,"BEAST":2.2}[difficulty]
        dist = abs(enemy_x - player_x)
        can_spend = enemy_super_gauge < 100 or enemy_gt_clone_charges > 0
        if enemy_super_gauge >= 100 and enemy_gt_clone_charges == 0 and random.random() < 0.030 * skill_chance:
            enemy_super_gauge = 0
            cutin_timer = CUTIN_FRAMES
            cutin_owner = "enemy"
            enemy_skill_cooldown = 240
            skill_text = ""
            skill_text_timer = 0
            print("P2超必殺 影分身！")
        elif (can_spend and enemy_hp <= max_hp_for(enemy_char) * 0.55 and dist > 180
                and GT_DRUM_COST <= enemy_super_gauge and random.random() < 0.020 * skill_chance):
            enemy_super_gauge = enemy_super_gauge - GT_DRUM_COST
            enemy_gt_drum_timer = 48
            enemy_skill_cooldown = 170
            skill_text = "P2 ドラム！"
            skill_text_timer = 45
            print("P2 GTドラム！")
        elif (can_spend and 120 <= dist <= 340 and GT_DRILL_COST <= enemy_super_gauge
                and random.random() < 0.016 * skill_chance):
            enemy_super_gauge = enemy_super_gauge - GT_DRILL_COST
            enemy_gt_drill_timer = 38
            enemy_gt_drill_dir = -facing
            enemy_gt_drill_hit_done = False
            enemy_skill_cooldown = 110
            skill_text = "P2 GTドリル！"
            skill_text_timer = 40
            print("P2 GTドリル！")
        elif (can_spend and 90 <= dist <= 250 and GT_DROPKICK_COST <= enemy_super_gauge
                and random.random() < 0.014 * skill_chance):
            enemy_super_gauge = enemy_super_gauge - GT_DROPKICK_COST
            enemy_gt_dropkick_timer = 34
            enemy_gt_dropkick_dir = -facing
            enemy_gt_dropkick_hit_done = False
            enemy_velocity_y = -9
            enemy_on_ground = False
            enemy_skill_cooldown = 130
            skill_text = "P2 ドロップキック！"
            skill_text_timer = 45
            print("P2 GTドロップキック！")
    # --- KMR固有スキル (R:稲妻1/5 T:カウンター1/4 SPACE:なめてんじゃねーぞ H:カレーバースト) ---
    # 攻撃力高め（1.35倍）・発生は普通・HP280。必殺は稲妻と超必殺だけ
    is_kmr = (player_char == "long_coat")
    can_kmr = (is_kmr and intro_timer == 0 and cutin_timer == 0 and not game_over and player_stun == 0
               and (attack_timer == 0 or p1_cancel_ready) and on_ground and not crouching and mur_grab_state == "" and not kmr_busy)
    # 超必殺のSPACE入力はバッファに溜める。攻撃の硬直中・空中・稲妻中などに押しても
    # 入力が捨てられず、動けるようになった瞬間に発動する（24フレーム有効）
    if is_kmr and pygame.K_SPACE in pressed_mash and intro_timer == 0 and cutin_timer == 0 and not game_over:
        kmr_super_buffer = 24
    elif kmr_super_buffer > 0:
        kmr_super_buffer = kmr_super_buffer - 1
    # 超必殺はしゃがみ中・ガード中からでも出せる（通常必殺のU/Iは今まで通り）
    can_kmr_super = (is_kmr and intro_timer == 0 and cutin_timer == 0 and not game_over and player_stun == 0
                     and (attack_timer == 0 or p1_cancel_ready) and on_ground and mur_grab_state == "" and not kmr_busy)
    if can_kmr and not guarding:
        if pygame.K_u in pressed_mash and (training or super_gauge >= KMR_LIGHTNING_COST):
            if not training:
                super_gauge = super_gauge - KMR_LIGHTNING_COST
            kmr_lightning_timer = 38
            kmr_lightning_x = enemy_x + 25
            attack_timer = 42
            player_attack_total = 42
            player_attack_kind = "kmr_lightning"
            skill_text = "稲妻！"
            skill_text_timer = 45
            print("KMR稲妻！ 黒雲が相手の頭上に集まる")
        elif pygame.K_i in pressed_mash and kmr_counter_timer == 0 and (training or super_gauge >= KMR_COUNTER_COST):
            if not training:
                super_gauge = super_gauge - KMR_COUNTER_COST
            kmr_counter_timer = 28
            attack_timer = 28
            player_attack_total = 28
            player_attack_kind = "kmr_counter"
            skill_text = "カウンター構え！"
            skill_text_timer = 40
            print("KMRカウンター構え！ 受けた技の1.5倍で返す")
    if can_kmr_super and kmr_super_buffer > 0 and (training or super_gauge >= KMR_SUPER_MIN_GAUGE):
        # ゲージが一部（1/5以上）でも出せる。全消費して、溜めた割合だけ連打が長くなる
        kmr_super_buffer = 0
        _ratio = 1.0 if training else min(1.0, super_gauge / 100)
        kmr_barrage_max_hits = max(2, int(round(KMR_BARRAGE_MAX_HITS * _ratio)))
        super_gauge = 0
        cutin_timer = CUTIN_FRAMES
        cutin_owner = "player"
        attack_timer = 55
        player_attack_total = 55
        player_attack_kind = "kmr_super"
        skill_text = ""
        skill_text_timer = 0
        print("超必殺 なめてんじゃねーぞ！", kmr_barrage_max_hits, "発")
    # 稲妻: 黒雲が相手を追い、落雷はジャンプでもしゃがみでもよけられない。ガードすれば0ダメージ
    if kmr_lightning_timer > 0 and cutin_timer == 0:
        if kmr_lightning_timer > 14:
            kmr_lightning_x = enemy_x + 25
            if player_stun > 0 or game_over:
                kmr_lightning_timer = 0
                print("KMR稲妻中断！")
        if kmr_lightning_timer > 0:
            kmr_lightning_timer = kmr_lightning_timer - 1
            if kmr_lightning_timer == 14 and not game_over:
                enemy_guarded = (two_player and p2_guarding) or ((not training) and random.randint(1,100) <= params[difficulty]["guard"] and (enemy_timer < params[difficulty]["interval"] - 10 or difficulty in ("INSANE","BEAST")))
                if enemy_guarded:
                    enemy_guard_timer = 14
                    enemy_stun = 0
                    print("稲妻ガード！ 0ダメージ")
                else:
                    enemy_hp = max(0, enemy_hp - player_damage(20))
                    enemy_stun = 26
                    enemy_hit_heavy = True
                    enemy_vx = 4 * facing
                    print("稲妻命中！ P2 HP:", enemy_hp)
                    if enemy_hp <= 0:
                        game_over = True
                        print("K.O.!")
                hitstop = 5
                shake = max(shake, 7)
                spawn_clash_effect(kmr_lightning_x, enemy_y + 35)
    if enemy_kmr_lightning_timer > 0 and cutin_timer == 0:
        if enemy_kmr_lightning_timer > 14:
            enemy_kmr_lightning_x = player_x + 25
            if enemy_stun > 0 or game_over:
                enemy_kmr_lightning_timer = 0
                print("P2 KMR稲妻中断！")
        if enemy_kmr_lightning_timer > 0:
            enemy_kmr_lightning_timer = enemy_kmr_lightning_timer - 1
            if enemy_kmr_lightning_timer == 14 and not game_over:
                parried = try_parry()
                blocked = guarding
                if parried or blocked:
                    if blocked and not parried:
                        player_guard_hit_timer = 14
                    print("P2稲妻ガード！ 0ダメージ")
                else:
                    player_hp = max(0, player_hp - enemy_damage(20))
                    player_stun = 26
                    player_hit_heavy = True
                    player_vx = -4 * facing
                    print("P2稲妻命中！ P1 HP:", player_hp)
                    if player_hp <= 0:
                        game_over = True
                        print("P1 K.O.!")
                hitstop = 5
                shake = max(shake, 7)
                spawn_clash_effect(enemy_kmr_lightning_x, player_y + 35)
    # なめてんじゃねーぞ！ 近距離必中の拳連打（MAXで12連撃・合計60。ゲージ一部なら短く、最後は吹っ飛ばす）
    if kmr_barrage_timer > 0 and cutin_timer == 0 and not game_over:
        if player_stun > 0 and kmr_barrage_hits < kmr_barrage_max_hits:
            kmr_barrage_timer = 0
            print("拳連打中断！")
        else:
            kmr_barrage_timer = kmr_barrage_timer - 1
            attack_timer = max(attack_timer, 2)
            if kmr_barrage_hits < kmr_barrage_max_hits:
                enemy_x = max(0, min(750, player_x + kmr_barrage_dir * 85))
                enemy_y = 300
                enemy_velocity_y = 0
                enemy_on_ground = True
                enemy_vx = 0
                enemy_stun = max(enemy_stun, 10)
                if kmr_barrage_timer % 7 == 0:
                    kmr_barrage_hits = kmr_barrage_hits + 1
                    enemy_hp = max(0, enemy_hp - 5)
                    enemy_hit_heavy = True
                    shake = max(shake, 5)
                    spawn_clash_effect(enemy_x + 25, enemy_y + 30)
                    print("拳連打", kmr_barrage_hits, "発目！ P2 HP:", enemy_hp)
                    if enemy_gt_clone_charges > 0 or frame_enemy_counter:
                        kmr_barrage_timer = 0
                        print("拳連打が無効化された！")
                    elif kmr_barrage_hits >= kmr_barrage_max_hits:
                        enemy_vx = 13 * kmr_barrage_dir
                        enemy_velocity_y = -8
                        enemy_on_ground = False
                        enemy_stun = 36
                        print("拳連打 最後の一撃！")
                    if enemy_hp <= 0:
                        game_over = True
                        kmr_barrage_timer = 0
                        print("K.O.!")
    if enemy_kmr_barrage_timer > 0 and cutin_timer == 0 and not game_over:
        if enemy_stun > 0 and enemy_kmr_barrage_hits < enemy_kmr_barrage_max_hits:
            enemy_kmr_barrage_timer = 0
            print("P2拳連打中断！")
        else:
            enemy_kmr_barrage_timer = enemy_kmr_barrage_timer - 1
            if enemy_kmr_barrage_hits < enemy_kmr_barrage_max_hits:
                player_x = max(0, min(750, enemy_x + enemy_kmr_barrage_dir * 85))
                player_y = 300
                velocity_y = 0
                on_ground = True
                player_vx = 0
                player_stun = max(player_stun, 10)
                if enemy_kmr_barrage_timer % 7 == 0:
                    if enemy_kmr_barrage_hits == 0 and try_parry():
                        enemy_kmr_barrage_timer = 0
                        player_stun = 0
                        print("パリイで拳連打を止めた！")
                    else:
                        enemy_kmr_barrage_hits = enemy_kmr_barrage_hits + 1
                        player_hp = max(0, player_hp - 5)
                        player_hit_heavy = True
                        shake = max(shake, 5)
                        spawn_clash_effect(player_x + 25, player_y + 30)
                        print("P2拳連打", enemy_kmr_barrage_hits, "発目！ P1 HP:", player_hp)
                        if gt_clone_charges > 0 or frame_player_counter:
                            enemy_kmr_barrage_timer = 0
                            print("P2拳連打が無効化された！")
                        elif enemy_kmr_barrage_hits >= enemy_kmr_barrage_max_hits:
                            player_vx = 13 * enemy_kmr_barrage_dir
                            velocity_y = -8
                            on_ground = False
                            player_stun = 36
                            print("P2拳連打 最後の一撃！")
                        if player_hp <= 0:
                            game_over = True
                            enemy_kmr_barrage_timer = 0
                            print("P1 K.O.!")
    # 敵KMR AI: 稲妻 / 相手の攻撃にカウンター / ゲージ半分以上で近距離なら超必殺（部分ゲージでも使う）
    if (enemy_char == "long_coat" and intro_timer == 0 and cutin_timer == 0 and not training and not two_player
            and not game_over and enemy_stun == 0 and enemy_on_ground and not enemy_crouching
            and mur_grab_state == "" and not enemy_kmr_busy and enemy_skill_cooldown == 0):
        skill_chance = {"EASY":0.35,"NORMAL":0.55,"HARD":0.8,"ONI":1.1,"INSANE":1.6,"BEAST":2.2}[difficulty]
        dist = abs(enemy_x - player_x)
        if (enemy_super_gauge >= 50 and dist <= KMR_BARRAGE_RANGE
                and random.random() < (0.040 if enemy_super_gauge >= 100 else 0.020) * skill_chance):
            enemy_kmr_barrage_max_hits = max(2, int(round(KMR_BARRAGE_MAX_HITS * min(1.0, enemy_super_gauge / 100))))
            enemy_super_gauge = 0
            cutin_timer = CUTIN_FRAMES
            cutin_owner = "enemy"
            enemy_skill_cooldown = 240
            skill_text = ""
            skill_text_timer = 0
            print("P2超必殺 なめてんじゃねーぞ！", enemy_kmr_barrage_max_hits, "発")
        elif (enemy_kmr_counter_timer == 0 and KMR_COUNTER_COST <= enemy_super_gauge < 100
                and dist <= 230 and (attack_timer > 0 or curry_active)
                and random.random() < 0.030 * skill_chance):
            enemy_super_gauge = enemy_super_gauge - KMR_COUNTER_COST
            enemy_kmr_counter_timer = 28
            enemy_skill_cooldown = 120
            skill_text = "P2 カウンター構え！"
            skill_text_timer = 40
            print("P2 KMRカウンター構え！")
        elif (KMR_LIGHTNING_COST <= enemy_super_gauge < 100
                and random.random() < 0.014 * skill_chance):
            enemy_super_gauge = enemy_super_gauge - KMR_LIGHTNING_COST
            enemy_kmr_lightning_timer = 38
            enemy_kmr_lightning_x = player_x + 25
            enemy_skill_cooldown = 150
            skill_text = "P2 稲妻！"
            skill_text_timer = 45
            print("P2 KMR稲妻！")
    # --- YAJU固有スキル (論理キー U:ビースト I:アイスティー。どちらも超必殺でゲージMAX消費) ---
    # 基本スペックはShankhと同じ（HP240・通常技・Lカレーバースト）。通常必殺はない
    is_yaju = (player_char == "blue_suit")
    can_yaju = (is_yaju and intro_timer == 0 and cutin_timer == 0 and not game_over and player_stun == 0
                and (attack_timer == 0 or p1_cancel_ready) and on_ground and not crouching and mur_grab_state == "")
    if can_yaju and not guarding and (super_gauge >= 100 or training):
        if pygame.K_u in pressed_mash and not yaju_beast:
            super_gauge = 0
            cutin_timer = CUTIN_FRAMES
            cutin_owner = "player"
            cutin_kind = "beast"
            attack_timer = 55
            player_attack_total = 55
            player_attack_kind = "yaju_beast"
            skill_text = ""
            skill_text_timer = 0
            print("超必殺 ビースト！")
        elif pygame.K_i in pressed_mash and not yaju_beast:
            super_gauge = 0
            cutin_timer = CUTIN_FRAMES
            cutin_owner = "player"
            cutin_kind = "ice_tea"
            attack_timer = 55
            player_attack_total = 55
            player_attack_kind = "yaju_ice_tea"
            skill_text = ""
            skill_text_timer = 0
            print("超必殺 アイスティー！")
        elif pygame.K_u in pressed_mash and yaju_beast:
            # 一度ビースト化したら戻れない（ゲージは消費しない）
            skill_text = "もうビースト化してる（戻れない）"
            skill_text_timer = 50
        elif pygame.K_i in pressed_mash and yaju_beast:
            # ビースト化中はアイスティーは使えない（ゲージは消費しない）
            skill_text = "ビースト化中はアイスティー使えない"
            skill_text_timer = 50
    # 敵YAJU AI: ゲージMAXで、近ければビースト化（爆発を当てる）、そうでなければアイスティー
    if (enemy_char == "blue_suit" and intro_timer == 0 and cutin_timer == 0 and not training and not two_player
            and not game_over and enemy_stun == 0 and enemy_on_ground and not enemy_crouching
            and mur_grab_state == "" and enemy_skill_cooldown == 0 and enemy_super_gauge >= 100):
        skill_chance = {"EASY":0.35,"NORMAL":0.55,"HARD":0.8,"ONI":1.1,"INSANE":1.6,"BEAST":2.2}[difficulty]
        dist = abs(enemy_x - player_x)
        yaju_choice = ""
        if not enemy_yaju_beast and dist <= YAJU_BEAST_EXPLOSION_RADIUS + 55 and random.random() < 0.035 * skill_chance:
            yaju_choice = "beast"
        elif not enemy_yaju_beast and player_sleep_timer == 0 and random.random() < 0.025 * skill_chance:
            yaju_choice = "ice_tea"
        elif not enemy_yaju_beast and random.random() < 0.012 * skill_chance:
            yaju_choice = "beast"
        if yaju_choice:
            enemy_super_gauge = 0
            cutin_timer = CUTIN_FRAMES
            cutin_owner = "enemy"
            cutin_kind = yaju_choice
            enemy_skill_cooldown = 240
            skill_text = ""
            skill_text_timer = 0
            print("P2超必殺", "ビースト！" if yaju_choice == "beast" else "アイスティー！")
    # --- 葛城固有スキル (論理キー U:見切り1/5 I:素手1/3 SPACE:超必殺チャージダッシュ) ---
    # 刀モード: 斬撃の射程が長く、立ちガードで飛び道具を跳ね返す。Lは斬撃波。
    # 素手モード: 刀を地面に突き刺す。攻撃・移動が速い代わり射程が短く、跳ね返し/斬撃波/超必殺は不可。
    # 刀の近くでもう一度Iを押すと無料で拾える。
    is_katana = (player_char == "katana")
    can_katana = (is_katana and intro_timer == 0 and cutin_timer == 0 and not game_over
                  and player_stun == 0 and player_sleep_timer == 0
                  and (attack_timer == 0 or p1_cancel_ready) and on_ground and not crouching
                  and mur_grab_state == "" and katsuragi_super_state == ""
                  and katsuragi_mikiri_timer == 0 and katsuragi_plant_timer == 0)
    if can_katana and not guarding:
        if pygame.K_u in pressed_mash and (training or super_gauge >= KATSURAGI_MIKIRI_COST):
            if not training:
                super_gauge = super_gauge - KATSURAGI_MIKIRI_COST
            katsuragi_mikiri_timer = KATSURAGI_MIKIRI_WINDOW
            attack_timer = 22; player_attack_total = 22; player_attack_kind = "katsuragi_mikiri"
            skill_text = "見切り構え！"; skill_text_timer = 40
            print("葛城 見切り構え！")
        elif pygame.K_i in pressed_mash:
            if katsuragi_barehand:
                if katsuragi_sword_x is not None and abs(player_x + 25 - katsuragi_sword_x) <= KATSURAGI_PICKUP_RANGE:
                    katsuragi_plant_timer = 24; katsuragi_plant_pending = "pickup"
                    attack_timer = 24; player_attack_total = 24; player_attack_kind = "katsuragi_pickup"
                    skill_text = "刀を拾う！"; skill_text_timer = 45
                    print("葛城 刀を拾う！")
                else:
                    skill_text = "刀が遠い…刀の近くで" + ("T" if two_player else "I") + "を押して拾う"
                    skill_text_timer = 55
            elif training or super_gauge >= KATSURAGI_BAREHAND_COST:
                if not training:
                    super_gauge = super_gauge - KATSURAGI_BAREHAND_COST
                katsuragi_plant_timer = 26; katsuragi_plant_pending = "plant"
                attack_timer = 26; player_attack_total = 26; player_attack_kind = "katsuragi_plant"
                skill_text = "素手！ 刀を突き刺した"; skill_text_timer = 55
                print("葛城 素手！ 刀を突き刺した")
        elif pygame.K_SPACE in pressed_mash and (super_gauge >= 100 or training):
            if katsuragi_barehand:
                skill_text = "素手中は超必殺が出せない（刀を拾って）"; skill_text_timer = 55
            else:
                super_gauge = 0
                cutin_timer = CUTIN_FRAMES; cutin_owner = "player"
                attack_timer = 55; player_attack_total = 55; player_attack_kind = "katsuragi_super"
                skill_text = ""; skill_text_timer = 0
                print("超必殺 動くと当たらないだろ！？（SPACE長押しでチャージ）")
    frame_player_mikiri = is_katana and katsuragi_mikiri_timer > 0
    frame_enemy_mikiri = enemy_char == "katana" and enemy_katsuragi_mikiri_timer > 0
    # 刀を刺す/拾うモーション完了でモードが切り替わる（被弾・睡眠・つかみで中断）
    if katsuragi_plant_timer > 0 and cutin_timer == 0:
        if player_stun > 0 or player_sleep_timer > 0 or mur_grab_state != "" or game_over:
            katsuragi_plant_timer = 0; katsuragi_plant_pending = ""
            print("葛城 刀の刺し/拾い中断！")
        else:
            katsuragi_plant_timer = katsuragi_plant_timer - 1
            if katsuragi_plant_timer == 0:
                if katsuragi_plant_pending == "plant":
                    katsuragi_barehand = True
                    katsuragi_sword_x = max(25, min(775, player_x + 25 + facing * 30))
                    print("葛城 素手モード（速いが射程が短い）刀の位置:", katsuragi_sword_x)
                elif katsuragi_plant_pending == "pickup":
                    katsuragi_barehand = False; katsuragi_sword_x = None
                    print("葛城 刀モードに戻った")
                katsuragi_plant_pending = ""
    if enemy_katsuragi_plant_timer > 0 and cutin_timer == 0:
        if enemy_stun > 0 or enemy_sleep_timer > 0 or mur_grab_state != "" or game_over:
            enemy_katsuragi_plant_timer = 0; enemy_katsuragi_plant_pending = ""
            print("P2葛城 刀の刺し/拾い中断！")
        else:
            enemy_katsuragi_plant_timer = enemy_katsuragi_plant_timer - 1
            if enemy_katsuragi_plant_timer == 0:
                if enemy_katsuragi_plant_pending == "plant":
                    enemy_katsuragi_barehand = True
                    enemy_katsuragi_sword_x = max(25, min(775, enemy_x + 25 - facing * 30))
                    print("P2葛城 素手モード 刀の位置:", enemy_katsuragi_sword_x)
                elif enemy_katsuragi_plant_pending == "pickup":
                    enemy_katsuragi_barehand = False; enemy_katsuragi_sword_x = None
                    print("P2葛城 刀モードに戻った")
                enemy_katsuragi_plant_pending = ""
    # 見切り: 構え中に相手が攻撃モーション/飛び道具を出していたら見切って1秒スタン
    # （実際に被弾したフレームは後処理でも無効化＋スタンする）
    if katsuragi_mikiri_timer > 0 and cutin_timer == 0:
        katsuragi_mikiri_timer = katsuragi_mikiri_timer - 1
        _opp_attacking = (enemy_stun == 0 and enemy_sleep_timer == 0 and not game_over
                          and abs(enemy_x - player_x) <= KATSURAGI_MIKIRI_RANGE and (
                              (two_player and p2_attack_timer > 0 and p2_attack_kind in ATTACKS)
                              or (not two_player and not training
                                  and enemy_timer >= params[difficulty]["interval"] - 12
                                  and enemy_attack_kind in ATTACKS)
                              or enemy_flag_timer > 0 or enemy_mur_sword_thrust_timer > 0
                              or enemy_gt_drill_timer > 0 or enemy_gt_dropkick_timer > 0
                              or enemy_komai_charge_release_timer > 0 or enemy_komai_tackle_timer > 0
                              or enemy_kmr_barrage_timer > 0
                              or (enemy_curry_active and abs(enemy_curry_x - player_x) < KATSURAGI_MIKIRI_PROJECTILE_RANGE)
                              or any(b[3] == 0 and abs(b[0] - player_x) < KATSURAGI_MIKIRI_PROJECTILE_RANGE - 10 for b in enemy_water_balls)))
        if _opp_attacking:
            katsuragi_mikiri_timer = 0
            if enemy_curry_active and abs(enemy_curry_x - player_x) < KATSURAGI_MIKIRI_PROJECTILE_RANGE:
                enemy_curry_active = False  # 飛び道具を斬り落とす
            if enemy_char == "black_jacket" and enemy_komai_armor_timer > 0:
                skill_text = "見切り！ しかしアーマーで怯まない"; skill_text_timer = 60
                print("見切り成功！ しかしP2 KOMAIはアーマーで怯まない")
            else:
                enemy_stun = max(enemy_stun, KATSURAGI_MIKIRI_STUN)
                enemy_vx = 0; enemy_dash_timer = 0; enemy_timer = 0
                enemy_komai_charge_frames = 0
                if two_player:
                    p2_attack_timer = 0; p2_pending_kind = ""; p2_pending_timer = 0
                hitstop = max(hitstop, 5); shake = max(shake, 5)
                spawn_clash_effect(enemy_x + 25, enemy_y + 35)
                skill_text = "見切り！ 相手が1秒スタン"; skill_text_timer = 65
                print("見切り成功！ P2が1秒スタン")
    if enemy_katsuragi_mikiri_timer > 0 and cutin_timer == 0:
        enemy_katsuragi_mikiri_timer = enemy_katsuragi_mikiri_timer - 1
        enemy_timer = 0
        _opp_attacking = (player_stun == 0 and player_sleep_timer == 0 and not game_over
                          and abs(enemy_x - player_x) <= KATSURAGI_MIKIRI_RANGE and (
                              (attack_timer > 0 and player_attack_kind in ATTACKS)
                              or flag_timer > 0 or mur_sword_thrust_timer > 0
                              or gt_drill_timer > 0 or gt_dropkick_timer > 0
                              or komai_charge_release_timer > 0 or komai_tackle_timer > 0
                              or kmr_barrage_timer > 0
                              or (curry_active and abs(curry_x - enemy_x) < KATSURAGI_MIKIRI_PROJECTILE_RANGE)
                              or any(b[3] == 0 and abs(b[0] - enemy_x) < KATSURAGI_MIKIRI_PROJECTILE_RANGE - 10 for b in water_balls)))
        if _opp_attacking:
            enemy_katsuragi_mikiri_timer = 0
            if curry_active and abs(curry_x - enemy_x) < KATSURAGI_MIKIRI_PROJECTILE_RANGE:
                curry_active = False
            if player_char == "black_jacket" and komai_armor_timer > 0:
                skill_text = "P2見切り！ しかしアーマーで怯まない"; skill_text_timer = 60
                print("P2見切り成功！ しかしKOMAIはアーマーで怯まない")
            else:
                player_stun = max(player_stun, KATSURAGI_MIKIRI_STUN)
                player_vx = 0; dash_timer = 0
                attack_timer = 0; komai_charge_frames = 0
                hitstop = max(hitstop, 5); shake = max(shake, 5)
                spawn_clash_effect(player_x + 25, player_y + 35)
                skill_text = "P2見切り！ 1秒スタン"; skill_text_timer = 65
                print("P2見切り成功！ P1が1秒スタン")
    # 超必殺「動くと当たらないだろ！？」: SPACE長押しチャージ→離すと壁までダッシュ→
    # 反対の壁から戻ってきて同じ方向へもう一度ダッシュ（往復で2回当たる。溜めるほど強い）
    if katsuragi_super_state and cutin_timer == 0:
        if game_over:
            katsuragi_super_state = ""; katsuragi_super_charge = 0
        else:
            attack_timer = max(attack_timer, 3)
            player_attack_total = max(player_attack_total, 3)
            player_attack_kind = "katsuragi_super"
            if katsuragi_super_state == "charge":
                if player_sleep_timer > 0 or mur_grab_state != "":
                    katsuragi_super_state = ""; katsuragi_super_charge = 0; attack_timer = 0
                    skill_text = "超必殺中断！"; skill_text_timer = 50
                    print("葛城 超必殺チャージ中断！")
                else:
                    katsuragi_super_charge = min(90, katsuragi_super_charge + 1)
                    if (not keys[pygame.K_SPACE] and katsuragi_super_charge >= 18) or katsuragi_super_charge >= 90:
                        katsuragi_super_state = "dash1"; katsuragi_super_hit_done = False
                        skill_text = "動くと当たらないだろ！？"; skill_text_timer = 60
                        print("葛城 超必殺ダッシュ！ チャージ", katsuragi_super_charge)
            elif katsuragi_super_state in ("dash1", "dash2"):
                player_y = 300; velocity_y = 0; on_ground = True; player_vx = 0
                player_x = max(0, min(750, player_x + 23 * katsuragi_super_dir))
                if not katsuragi_super_hit_done and abs(enemy_x - player_x) < 62 and enemy_y > 190:
                    katsuragi_super_hit_done = True
                    _armor = enemy_char == "black_jacket" and enemy_komai_armor_timer > 0
                    enemy_guarded = (not _armor) and ((two_player and p2_guarding)
                        or ((not training) and enemy_sleep_timer == 0
                            and random.randint(1, 100) <= params[difficulty]["guard"]))
                    _dmg = 3 if enemy_guarded else int(round(13 + katsuragi_super_charge * 0.14))
                    enemy_hp = max(0, enemy_hp - _dmg)
                    enemy_vx = (3 if enemy_guarded else 11) * katsuragi_super_dir
                    enemy_stun = 0 if enemy_guarded or _armor else 30
                    enemy_hit_heavy = not enemy_guarded
                    if enemy_guarded:
                        enemy_guard_timer = 14
                    elif not _armor:
                        enemy_velocity_y = -8; enemy_on_ground = False
                    hitstop = max(hitstop, 6); shake = max(shake, 7)
                    spawn_clash_effect(enemy_x + 25, enemy_y + 35)
                    print("葛城 超必殺命中！", _dmg, "P2 HP:", enemy_hp)
                    if enemy_hp <= 0:
                        game_over = True
                        print("K.O.!")
                if (katsuragi_super_dir == 1 and player_x >= 750) or (katsuragi_super_dir == -1 and player_x <= 0):
                    if katsuragi_super_state == "dash1":
                        katsuragi_super_state = "wait"; katsuragi_super_timer = 14
                        spawn_gt_smoke(player_x + 25, player_y + 35)
                    else:
                        katsuragi_super_state = ""; katsuragi_super_charge = 0
                        attack_timer = 34; player_attack_total = 34
                        print("葛城 超必殺終了")
            elif katsuragi_super_state == "wait":
                katsuragi_super_timer = katsuragi_super_timer - 1
                if katsuragi_super_timer <= 0:
                    player_x = 0 if katsuragi_super_dir == 1 else 750
                    player_y = 300; velocity_y = 0; on_ground = True
                    katsuragi_super_state = "dash2"; katsuragi_super_hit_done = False
                    spawn_gt_smoke(player_x + 25, player_y + 35)
                    skill_text = "反対の壁から戻ってきた！"; skill_text_timer = 50
                    print("葛城 反対の壁から戻ってきた！")
    if enemy_katsuragi_super_state and cutin_timer == 0:
        if game_over:
            enemy_katsuragi_super_state = ""; enemy_katsuragi_super_charge = 0
        else:
            enemy_timer = 0
            if two_player:
                p2_attack_timer = max(p2_attack_timer, 3)
                p2_attack_total = max(p2_attack_total, 3)
                p2_attack_kind = "katsuragi_super"; enemy_attack_kind = "katsuragi_super"
            if enemy_katsuragi_super_state == "charge":
                if enemy_sleep_timer > 0 or mur_grab_state != "":
                    enemy_katsuragi_super_state = ""; enemy_katsuragi_super_charge = 0
                    if two_player:
                        p2_attack_timer = 0
                    skill_text = "P2超必殺中断！"; skill_text_timer = 50
                    print("P2葛城 超必殺チャージ中断！")
                else:
                    enemy_katsuragi_super_charge = min(90, enemy_katsuragi_super_charge + 1)
                    _held = bool(keys[pygame.K_RETURN] or keys[pygame.K_KP_ENTER]) if two_player else enemy_katsuragi_super_charge < 55
                    if (not _held and enemy_katsuragi_super_charge >= 18) or enemy_katsuragi_super_charge >= 90:
                        enemy_katsuragi_super_state = "dash1"; enemy_katsuragi_super_hit_done = False
                        skill_text = "P2 動くと当たらないだろ！？"; skill_text_timer = 60
                        print("P2葛城 超必殺ダッシュ！ チャージ", enemy_katsuragi_super_charge)
            elif enemy_katsuragi_super_state in ("dash1", "dash2"):
                enemy_y = 300; enemy_velocity_y = 0; enemy_on_ground = True; enemy_vx = 0
                enemy_x = max(0, min(750, enemy_x + 23 * enemy_katsuragi_super_dir))
                if not enemy_katsuragi_super_hit_done and abs(player_x - enemy_x) < 62 and player_y > 190:
                    enemy_katsuragi_super_hit_done = True
                    _armor = player_char == "black_jacket" and komai_armor_timer > 0
                    _parried = try_parry()
                    _blocked = guarding and not _armor and not _parried
                    _dmg = 0 if _parried or (just_guard and guarding) else (3 if _blocked else int(round(13 + enemy_katsuragi_super_charge * 0.14)))
                    player_hp = max(0, player_hp - _dmg)
                    player_vx = 0 if _parried else (3 if _blocked else 11) * enemy_katsuragi_super_dir
                    player_stun = 0 if _parried or _blocked or _armor else 30
                    player_hit_heavy = not _blocked and not _parried
                    if _blocked:
                        player_guard_hit_timer = 14
                    elif not _parried and not _armor:
                        velocity_y = -8; on_ground = False
                    hitstop = max(hitstop, 6); shake = max(shake, 7)
                    spawn_clash_effect(player_x + 25, player_y + 35)
                    print("P2葛城 超必殺命中！", _dmg, "P1 HP:", player_hp)
                    if player_hp <= 0:
                        game_over = True
                        print("P1 K.O.!")
                if (enemy_katsuragi_super_dir == 1 and enemy_x >= 750) or (enemy_katsuragi_super_dir == -1 and enemy_x <= 0):
                    if enemy_katsuragi_super_state == "dash1":
                        enemy_katsuragi_super_state = "wait"; enemy_katsuragi_super_timer = 14
                        spawn_gt_smoke(enemy_x + 25, enemy_y + 35)
                    else:
                        enemy_katsuragi_super_state = ""; enemy_katsuragi_super_charge = 0
                        if two_player:
                            p2_attack_timer = 34; p2_attack_total = 34
                        enemy_skill_cooldown = max(enemy_skill_cooldown, 60)
                        print("P2葛城 超必殺終了")
            elif enemy_katsuragi_super_state == "wait":
                enemy_katsuragi_super_timer = enemy_katsuragi_super_timer - 1
                if enemy_katsuragi_super_timer <= 0:
                    enemy_x = 0 if enemy_katsuragi_super_dir == 1 else 750
                    enemy_y = 300; enemy_velocity_y = 0; enemy_on_ground = True
                    enemy_katsuragi_super_state = "dash2"; enemy_katsuragi_super_hit_done = False
                    spawn_gt_smoke(enemy_x + 25, enemy_y + 35)
                    skill_text = "P2 反対の壁から戻ってきた！"; skill_text_timer = 50
                    print("P2葛城 反対の壁から戻ってきた！")
    # --- ひでし固有（U:やめちくりバスター ゲージ70%・必中。怒り後は必殺技消滅） ---
    if player_char == "gym" and not hideshi_rage and 0 < player_hp <= HIDESHI_MAX_HP // 2 and not game_over:
        hideshi_rage = True; hideshi_rage_timer = 50
        player_stun = 0; player_invuln_timer = max(player_invuln_timer, 50)
        skill_text = "痛いんだよおおおお！"; skill_text_timer = 90
        print("ひでし怒りモード！上裸体操服・腕4本・刀4本")
    if enemy_char == "gym" and not enemy_hideshi_rage and 0 < enemy_hp <= HIDESHI_MAX_HP // 2 and not game_over:
        enemy_hideshi_rage = True; enemy_hideshi_rage_timer = 50
        enemy_stun = 0; enemy_invuln_timer = max(enemy_invuln_timer, 50)
        skill_text = "P2 痛いんだよおおおお！"; skill_text_timer = 90
        print("P2ひでし怒りモード！")
    if hideshi_rage_timer > 0 and cutin_timer == 0:
        hideshi_rage_timer = hideshi_rage_timer - 1
    if enemy_hideshi_rage_timer > 0 and cutin_timer == 0:
        enemy_hideshi_rage_timer = enemy_hideshi_rage_timer - 1
    _can_hideshi = (player_char == "gym" and intro_timer == 0 and cutin_timer == 0 and not game_over
                    and player_stun == 0 and player_sleep_timer == 0 and on_ground and not crouching
                    and not guarding and mur_grab_state == "" and hideshi_buster_timer == 0
                    and (attack_timer == 0 or p1_cancel_ready))
    if _can_hideshi:
        if hideshi_rage:
            if any(k in pressed_mash for k in (pygame.K_u, pygame.K_i, pygame.K_o, pygame.K_SPACE)):
                skill_text = "怒りモードでは必殺技が出せない！"; skill_text_timer = 50
        elif pygame.K_u in pressed_mash and (training or super_gauge >= HIDESHI_BUSTER_COST):
            if p1_cancel_ready:
                consume_combo_cancel(p1_route)
            if not training:
                super_gauge = super_gauge - HIDESHI_BUSTER_COST
            hideshi_buster_timer = 50
            attack_timer = 50; player_attack_total = 50; player_attack_kind = "hideshi_buster"
            skill_text = "やめちくりバスター！"; skill_text_timer = 70
            print("ひでし やめちくりバスター！")
        elif any(k in pressed_mash for k in (pygame.K_i, pygame.K_o, pygame.K_SPACE)):
            skill_text = "ひでしの必殺技はUのやめちくりバスターだけ"; skill_text_timer = 50
    # 敵ひでしAI: 怒り前にゲージ70%以上でバスター。怒り後は通常技のみ
    if (enemy_char == "gym" and not enemy_hideshi_rage and intro_timer == 0 and cutin_timer == 0
            and not training and not two_player and not game_over and enemy_stun == 0
            and enemy_sleep_timer == 0 and enemy_on_ground and not enemy_crouching
            and mur_grab_state == "" and enemy_skill_cooldown == 0 and enemy_hideshi_buster_timer == 0
            and enemy_super_gauge >= HIDESHI_BUSTER_COST):
        skill_chance = {"EASY":0.35,"NORMAL":0.55,"HARD":0.8,"ONI":1.1,"INSANE":1.6,"BEAST":2.2}[difficulty]
        if random.random() < 0.025 * skill_chance:
            enemy_super_gauge = enemy_super_gauge - HIDESHI_BUSTER_COST
            enemy_hideshi_buster_timer = 50; enemy_skill_cooldown = 240
            skill_text = "P2 やめちくりバスター！"; skill_text_timer = 70
            print("P2ひでし やめちくりバスター！")
    # バスター本体: 相手へ突っ込んで必中（ジャンプ・しゃがみでも当たる。ガードで軽減）
    if hideshi_buster_timer > 0 and cutin_timer == 0 and not game_over:
        hideshi_buster_timer = hideshi_buster_timer - 1
        attack_timer = max(attack_timer, hideshi_buster_timer)
        if hideshi_buster_timer > 20:
            player_x = max(0, min(750, player_x + (14 if enemy_x > player_x else -14)))
        if hideshi_buster_timer == 20:
            _guarded = (two_player and p2_guarding) or ((not training) and enemy_sleep_timer == 0 and random.randint(1,100) <= params[difficulty]["guard"])
            enemy_hp = max(0, enemy_hp - (12 if _guarded else 38))
            if not (enemy_char == "black_jacket" and enemy_komai_armor_timer > 0):
                enemy_stun = max(enemy_stun, 25 if _guarded else 45)
            enemy_vx = 9 * facing; enemy_hit_heavy = True; hitstop = max(hitstop, 7)
            if enemy_hp <= 0:
                game_over = True
            print("やめちくりバスター命中！ P2 HP:", enemy_hp)
    if enemy_hideshi_buster_timer > 0 and cutin_timer == 0 and not game_over:
        enemy_hideshi_buster_timer = enemy_hideshi_buster_timer - 1
        if enemy_hideshi_buster_timer > 20:
            enemy_x = max(0, min(750, enemy_x + (14 if player_x > enemy_x else -14)))
        if enemy_hideshi_buster_timer == 20:
            _guarded = guarding
            player_hp = max(0, player_hp - (12 if _guarded else 38))
            if not (player_char == "black_jacket" and komai_armor_timer > 0):
                player_stun = max(player_stun, 25 if _guarded else 45)
            player_vx = -9 * facing; player_hit_heavy = True; hitstop = max(hitstop, 7)
            if player_hp <= 0:
                game_over = True
            print("P2やめちくりバスター命中！ P1 HP:", player_hp)
    # --- kbtit固有スキル (U:槍投げ1/3 I:槍大回転1/2 SPACE:超必殺「おじさんだと盾に」) ---
    if player_slow_timer > 0 and cutin_timer == 0:
        player_slow_timer = player_slow_timer - 1
    if enemy_slow_timer > 0 and cutin_timer == 0:
        enemy_slow_timer = enemy_slow_timer - 1
    _can_kbtit = (player_char == "spear" and intro_timer == 0 and cutin_timer == 0 and not game_over
                  and player_stun == 0 and player_sleep_timer == 0 and on_ground and not crouching
                  and not guarding and mur_grab_state == "" and kbtit_spin_timer == 0
                  and kbtit_plant_timer == 0
                  and kbtit_super_timer == 0 and (attack_timer == 0 or p1_cancel_ready))
    if _can_kbtit:
        if pygame.K_o in pressed_mash:
            # O/Y/@: 槍を地面に突き刺して素手になる／刺さった槍の近くで拾う（無料）
            if kbtit_barehand:
                if kbtit_spear is not None and kbtit_spear[3] == "stuck" and abs(player_x + 25 - kbtit_spear[0]) <= KBTIT_PICKUP_RANGE:
                    kbtit_plant_timer = 24; kbtit_plant_pending = "pickup"
                    attack_timer = 24; player_attack_total = 24; player_attack_kind = "kbtit_pickup"
                    skill_text = "槍を拾う！"; skill_text_timer = 45
                    print("kbtit 槍を拾う！")
                elif kbtit_spear is not None and kbtit_spear[3] == "fly":
                    skill_text = "槍が飛んでる…刺さるまで待って"; skill_text_timer = 50
                else:
                    skill_text = "槍が遠い…槍の近くで" + ("Y" if two_player else "O") + "を押して拾う"
                    skill_text_timer = 55
            elif kbtit_spear is None:
                kbtit_plant_timer = 26; kbtit_plant_pending = "plant"
                attack_timer = 26; player_attack_total = 26; player_attack_kind = "kbtit_plant"
                skill_text = "素手！ 槍を突き刺した（黒閃3%）"; skill_text_timer = 60
                print("kbtit 素手！ 槍を突き刺した")
        elif kbtit_barehand and any(k in pressed_mash for k in (pygame.K_u, pygame.K_i, pygame.K_SPACE)):
            skill_text = "素手中は槍技・超必殺が出せない（槍を拾って）"; skill_text_timer = 55
        elif pygame.K_u in pressed_mash and not kbtit_barehand and kbtit_spear is None and (training or super_gauge >= KBTIT_THROW_COST):
            if p1_cancel_ready:
                consume_combo_cancel(p1_route)
            if not training:
                super_gauge = super_gauge - KBTIT_THROW_COST
            kbtit_spear = [player_x + 25 + facing * 55, 318, facing, "fly", 0]
            kbtit_barehand = True  # 投げた後は素手。槍は当たった場所/外れた場所に刺さり、拾うまで残る
            attack_timer = 34; player_attack_total = 34; player_attack_kind = "kbtit_throw"
            skill_text = "槍投げ！ 素手になった"; skill_text_timer = 55
            print("kbtit 槍投げ！")
        elif pygame.K_i in pressed_mash and not kbtit_barehand and (training or super_gauge >= KBTIT_SPIN_COST):
            if p1_cancel_ready:
                consume_combo_cancel(p1_route)
            if not training:
                super_gauge = super_gauge - KBTIT_SPIN_COST
            kbtit_spin_timer = 150
            attack_timer = 150; player_attack_total = 150; player_attack_kind = "kbtit_spin"
            skill_text = "槍大回転！"; skill_text_timer = 60
            print("kbtit 槍大回転！")
        elif pygame.K_SPACE in pressed_mash and not kbtit_barehand and (training or super_gauge >= 100):
            if p1_cancel_ready:
                consume_combo_cancel(p1_route)
            super_gauge = 0
            cutin_timer = CUTIN_FRAMES; cutin_owner = "player"; cutin_kind = "kbtit_super"
            super_timer = 0; curry_rain = []  # 超必殺中はカレーライスを一切出さない（金槍のみ）
            kbtit_super_timer = 240; kbtit_super_hits = 0
            attack_timer = 240; player_attack_total = 240; player_attack_kind = "kbtit_super"
            skill_text = ""; skill_text_timer = 0
            print("kbtit 超必殺 おじさんだと盾に！")
    # kbtit 槍を刺す/拾うモーション完了で切り替わる（被弾・睡眠・つかみで中断）
    if kbtit_plant_timer > 0 and cutin_timer == 0:
        if player_stun > 0 or player_sleep_timer > 0 or mur_grab_state != "" or game_over:
            kbtit_plant_timer = 0; kbtit_plant_pending = ""
            print("kbtit 槍の刺し/拾い中断！")
        else:
            kbtit_plant_timer = kbtit_plant_timer - 1
            if kbtit_plant_timer == 0:
                if kbtit_plant_pending == "plant":
                    kbtit_barehand = True
                    kbtit_spear = [max(30, min(770, player_x + 25 + facing * 30)), 318, facing, "stuck", 999999]
                    print("kbtit 素手モード 槍の位置:", kbtit_spear[0])
                elif kbtit_plant_pending == "pickup":
                    kbtit_barehand = False; kbtit_spear = None
                    print("kbtit 槍モードに戻った")
                kbtit_plant_pending = ""
    if enemy_kbtit_plant_timer > 0 and cutin_timer == 0:
        if enemy_stun > 0 or enemy_sleep_timer > 0 or mur_grab_state != "" or game_over:
            enemy_kbtit_plant_timer = 0; enemy_kbtit_plant_pending = ""
            print("P2 kbtit 槍の刺し/拾い中断！")
        else:
            enemy_kbtit_plant_timer = enemy_kbtit_plant_timer - 1
            if enemy_kbtit_plant_timer == 0:
                if enemy_kbtit_plant_pending == "plant":
                    enemy_kbtit_barehand = True
                    enemy_kbtit_spear = [max(30, min(770, enemy_x + 25 - facing * 30)), 318, -facing, "stuck", 999999]
                    print("P2 kbtit 素手モード 槍の位置:", enemy_kbtit_spear[0])
                elif enemy_kbtit_plant_pending == "pickup":
                    enemy_kbtit_barehand = False; enemy_kbtit_spear = None
                    print("P2 kbtit 槍モードに戻った")
                enemy_kbtit_plant_pending = ""
    # 敵kbtit AI: MAXで超必殺 / 遠距離で槍投げ / 近距離で大回転 / 素手なら拾いに行く・たまに自分で刺す
    if (enemy_char == "spear" and intro_timer == 0 and cutin_timer == 0 and not training and not two_player
            and not game_over and enemy_stun == 0 and enemy_sleep_timer == 0 and enemy_on_ground
            and not enemy_crouching and mur_grab_state == "" and enemy_skill_cooldown == 0
            and enemy_kbtit_spin_timer == 0 and enemy_kbtit_super_timer == 0
            and enemy_kbtit_plant_timer == 0):
        skill_chance = {"EASY":0.35,"NORMAL":0.55,"HARD":0.8,"ONI":1.1,"INSANE":1.6,"BEAST":2.2}[difficulty]
        dist = abs(enemy_x - player_x)
        if (enemy_kbtit_barehand and enemy_kbtit_spear is not None and enemy_kbtit_spear[3] == "stuck"
                and abs(enemy_x + 25 - enemy_kbtit_spear[0]) <= KBTIT_PICKUP_RANGE
                and (enemy_hp < enemy_max_hp() * 0.45 or random.random() < 0.015 * skill_chance)):
            enemy_kbtit_plant_timer = 24; enemy_kbtit_plant_pending = "pickup"
            enemy_skill_cooldown = 90
            skill_text = "P2 槍を拾う！"; skill_text_timer = 45
            print("P2 kbtit 槍を拾う！")
        elif (enemy_kbtit_barehand and enemy_kbtit_spear is not None and enemy_kbtit_spear[3] == "stuck"
                and abs(enemy_x + 25 - enemy_kbtit_spear[0]) > KBTIT_PICKUP_RANGE
                and enemy_hp < enemy_max_hp() * 0.35):
            enemy_x = max(0, min(750, enemy_x + (6 if enemy_kbtit_spear[0] > enemy_x + 25 else -6)))
        elif (not enemy_kbtit_barehand and enemy_kbtit_spear is None and dist > 280
                and random.random() < 0.006 * skill_chance):
            enemy_kbtit_plant_timer = 26; enemy_kbtit_plant_pending = "plant"
            enemy_skill_cooldown = 200
            skill_text = "P2 素手！ 槍を突き刺した"; skill_text_timer = 55
            print("P2 kbtit 素手！")
        elif enemy_super_gauge >= 100 and not enemy_kbtit_barehand and random.random() < 0.030 * skill_chance:
            enemy_super_gauge = 0
            cutin_timer = CUTIN_FRAMES; cutin_owner = "enemy"; cutin_kind = "kbtit_super"
            enemy_super_timer = 0; enemy_curry_rain = []  # カレーライスは出さない（金槍のみ）
            enemy_kbtit_super_timer = 240; enemy_kbtit_super_hits = 0
            enemy_skill_cooldown = 280; skill_text = ""; skill_text_timer = 0
            print("P2超必殺 おじさんだと盾に！")
        elif (not enemy_kbtit_barehand and KBTIT_SPIN_COST <= enemy_super_gauge < 100 and dist <= 150
                and random.random() < 0.018 * skill_chance):
            enemy_super_gauge = enemy_super_gauge - KBTIT_SPIN_COST
            enemy_kbtit_spin_timer = 150; enemy_skill_cooldown = 220
            skill_text = "P2 槍大回転！"; skill_text_timer = 60
            print("P2 kbtit 槍大回転！")
        elif (not enemy_kbtit_barehand and KBTIT_THROW_COST <= enemy_super_gauge < 100 and enemy_kbtit_spear is None
                and dist > 220 and on_ground and not crouching
                and random.random() < 0.020 * skill_chance):
            enemy_super_gauge = enemy_super_gauge - KBTIT_THROW_COST
            enemy_kbtit_spear = [enemy_x + 25 - facing * 55, 318, -facing, "fly", 0]
            enemy_kbtit_barehand = True
            enemy_skill_cooldown = 180
            skill_text = "P2 槍投げ！ 素手になった"; skill_text_timer = 55
            print("P2 kbtit 槍投げ！")
    # 槍投げの飛翔・命中・刺さり（両側共通ロジックを2回分）
    for _owner in ("player", "enemy"):
        _spear = kbtit_spear if _owner == "player" else enemy_kbtit_spear
        if _spear is None or cutin_timer > 0 or game_over:
            continue
        if _spear[3] == "stuck":
            continue  # 刺さった槍は拾うまで残る（素手の間ずっと）
        _spear[0] = _spear[0] + 11 * _spear[2]
        if _owner == "player":
            _vx, _vy, _vcrouch = enemy_x, enemy_y, enemy_crouching
            _vrect = pygame.Rect(enemy_x, enemy_y + (50 if enemy_crouching else 0), 50, 30 if enemy_crouching else 80)
            _defended = (enemy_parry_timer > 0 or enemy_katsuragi_mikiri_timer > 0
                         or enemy_komai_counter_timer > 0 or enemy_gt_clone_charges > 0
                         or enemy_mirror_timer > 0)
        else:
            _vx, _vy, _vcrouch = player_x, player_y, crouching
            _vrect = pygame.Rect(player_x, player_y + (50 if crouching else 0), 50, 30 if crouching else 80)
            _defended = (shankh_parry_timer > 0 or katsuragi_mikiri_timer > 0
                         or komai_counter_timer > 0 or gt_clone_charges > 0
                         or player_mirror_timer > 0)
        _srect = pygame.Rect(_spear[0] - 30, _spear[1] - 9, 60, 18)
        if _srect.colliderect(_vrect):
            # ガード貫通。ジャンプ・しゃがみは判定が外れるので当たらない
            _spear[3] = "stuck"; _spear[4] = 999999
            _spear[0] = max(30, min(770, _vx + 25))
            if not _defended:
                if _owner == "player":
                    enemy_hp = max(0, enemy_hp - 23)
                    if not (enemy_char == "black_jacket" and enemy_komai_armor_timer > 0):
                        enemy_stun = max(enemy_stun, 25); enemy_slow_timer = KBTIT_SLOW_FRAMES
                    enemy_vx = 6 * _spear[2]; enemy_hit_heavy = True
                    if enemy_hp <= 0:
                        game_over = True
                    print("槍投げ命中！ガード貫通・攻撃速度低下 P2 HP:", enemy_hp)
                else:
                    player_hp = max(0, player_hp - 23)
                    if not (player_char == "black_jacket" and komai_armor_timer > 0):
                        player_stun = max(player_stun, 25); player_slow_timer = KBTIT_SLOW_FRAMES
                    player_vx = 6 * _spear[2]; player_hit_heavy = True
                    if player_hp <= 0:
                        game_over = True
                    print("P2槍投げ命中！ガード貫通・攻撃速度低下 P1 HP:", player_hp)
                hitstop = max(hitstop, 5)
                skill_text = "槍が刺さった！攻撃速度低下"; skill_text_timer = 65
            else:
                skill_text = "槍を防いだ！"; skill_text_timer = 50
        elif _spear[0] < 24 or _spear[0] > 776:
            # 外れた槍は地面に刺さる
            _spear[3] = "stuck"; _spear[4] = 999999
            _spear[0] = max(30, min(770, _spear[0]))
            print("槍投げは外れて地面に刺さった")
    # 槍大回転: 持続多段（18Fごとに判定）
    if kbtit_spin_timer > 0 and cutin_timer == 0 and not game_over:
        if player_stun > 0:
            kbtit_spin_timer = 0; attack_timer = min(attack_timer, player_stun)
            print("kbtit 被弾で槍大回転中断！")
        else:
            kbtit_spin_timer = kbtit_spin_timer - 1
            attack_timer = max(attack_timer, kbtit_spin_timer)
            if kbtit_spin_timer % 18 == 0 and abs(enemy_x - player_x) <= 150 and enemy_y > 190:
                _guarded = (two_player and p2_guarding) or ((not training) and enemy_sleep_timer == 0 and random.randint(1,100) <= params[difficulty]["guard"])
                enemy_hp = max(0, enemy_hp - (1 if _guarded else 6))
                if not _guarded:
                    enemy_stun = max(enemy_stun, 14); enemy_vx = 4 * facing
                if enemy_hp <= 0:
                    game_over = True
    if enemy_kbtit_spin_timer > 0 and cutin_timer == 0 and not game_over:
        if enemy_stun > 0:
            enemy_kbtit_spin_timer = 0
            print("P2 kbtit 被弾で槍大回転中断！")
        else:
            enemy_kbtit_spin_timer = enemy_kbtit_spin_timer - 1
            if enemy_kbtit_spin_timer % 18 == 0 and abs(player_x - enemy_x) <= 150 and player_y > 190:
                _guarded = guarding
                _parried = try_parry()
                if not _parried:
                    player_hp = max(0, player_hp - (1 if _guarded else 6))
                    if not _guarded:
                        player_stun = max(player_stun, 14); player_vx = -4 * facing
                    if player_hp <= 0:
                        game_over = True
    # 超必殺: 女神化して格子状に金槍を降らす（実体の飛び道具・当たり判定あり）
    # 格子の列（80px間隔、波ごとに40pxずらす）＋相手を追尾する槍1本でほぼ必中。
    # ガードしても削り2、素当たり8、最大8ヒット。
    if kbtit_super_timer > 0 and cutin_timer == 0 and not game_over:
        kbtit_super_timer = kbtit_super_timer - 1
        attack_timer = max(attack_timer, kbtit_super_timer)
        _elapsed = 240 - kbtit_super_timer
        if _elapsed % 24 == 1:
            _wave = _elapsed // 24
            for _i in range(10):
                _cx = 40 + _i * 80 + (40 if _wave % 2 else 0)
                if _cx <= 780:
                    kbtit_super_spears.append([_cx, -80, 15, "player", False, False])
            # 追尾槍: 相手の真上から降り、横に寄って追う（必中枠）
            kbtit_super_spears.append([enemy_x + 25, -80, 15, "player", True, False])
    if enemy_kbtit_super_timer > 0 and cutin_timer == 0 and not game_over:
        enemy_kbtit_super_timer = enemy_kbtit_super_timer - 1
        _elapsed = 240 - enemy_kbtit_super_timer
        if _elapsed % 24 == 1:
            _wave = _elapsed // 24
            for _i in range(10):
                _cx = 40 + _i * 80 + (40 if _wave % 2 else 0)
                if _cx <= 780:
                    kbtit_super_spears.append([_cx, -80, 15, "enemy", False, False])
            kbtit_super_spears.append([player_x + 25, -80, 15, "enemy", True, False])
    if kbtit_super_spears and cutin_timer == 0 and not game_over:
        for _sp in kbtit_super_spears:
            if _sp[4]:  # 追尾槍は相手の中心へ横移動して追う
                _tx = (enemy_x if _sp[3] == "player" else player_x) + 25
                _sp[0] += max(-4, min(4, _tx - _sp[0]))
            _sp[1] += _sp[2]
            if _sp[5]:
                continue
            _spear_rect = pygame.Rect(_sp[0] - 11, _sp[1] - 72, 22, 144)
            if _sp[3] == "player" and kbtit_super_hits < 8 and _spear_rect.colliderect(enemy_rect):
                _sp[5] = True
                _guarded = (two_player and p2_guarding) or ((not training) and enemy_sleep_timer == 0 and random.randint(1, 100) <= params[difficulty]["guard"])
                enemy_hp = max(0, enemy_hp - (2 if _guarded else 8))
                if not _guarded:
                    enemy_stun = max(enemy_stun, 18)
                    enemy_hit_heavy = False
                else:
                    enemy_guard_timer = max(enemy_guard_timer, 10)
                kbtit_super_hits += 1
                hitstop = max(hitstop, 3); shake = max(shake, 4)
                spawn_clash_effect(enemy_x + 25, min(enemy_y + 40, _sp[1] + 60))
                print("kbtit超必殺 金槍命中！", kbtit_super_hits, "ヒット P2 HP:", enemy_hp)
                if enemy_hp <= 0:
                    game_over = True
            elif _sp[3] == "enemy" and enemy_kbtit_super_hits < 8 and _spear_rect.colliderect(player_rect):
                _sp[5] = True
                _guarded = guarding
                player_hp = max(0, player_hp - (0 if (just_guard and _guarded) else 2 if _guarded else 8))
                if not _guarded:
                    player_stun = max(player_stun, 18)
                    player_hit_heavy = False
                elif not just_guard:
                    player_guard_hit_timer = max(player_guard_hit_timer, 10)
                enemy_kbtit_super_hits += 1
                hitstop = max(hitstop, 3); shake = max(shake, 4)
                spawn_clash_effect(player_x + 25, min(player_y + 40, _sp[1] + 60))
                print("P2 kbtit超必殺 金槍命中！", enemy_kbtit_super_hits, "ヒット P1 HP:", player_hp)
                if player_hp <= 0:
                    game_over = True
        kbtit_super_spears = [_sp for _sp in kbtit_super_spears if _sp[1] < 520]
    # 敵葛城AI: ゲージMAXで超必殺 / 相手の攻撃に見切り / 遠距離で素手 / 弱ったら刀を拾いに行く
    if (enemy_char == "katana" and intro_timer == 0 and cutin_timer == 0 and not training and not two_player
            and not game_over and enemy_stun == 0 and enemy_sleep_timer == 0 and enemy_on_ground
            and not enemy_crouching and mur_grab_state == "" and enemy_skill_cooldown == 0
            and enemy_katsuragi_super_state == "" and enemy_katsuragi_mikiri_timer == 0
            and enemy_katsuragi_plant_timer == 0):
        skill_chance = {"EASY":0.35,"NORMAL":0.55,"HARD":0.8,"ONI":1.1,"INSANE":1.6,"BEAST":2.2}[difficulty]
        dist = abs(enemy_x - player_x)
        if enemy_super_gauge >= 100 and not enemy_katsuragi_barehand and dist > 140 and random.random() < 0.030 * skill_chance:
            enemy_super_gauge = 0
            cutin_timer = CUTIN_FRAMES; cutin_owner = "enemy"
            enemy_skill_cooldown = 260
            skill_text = ""; skill_text_timer = 0
            print("P2超必殺 動くと当たらないだろ！？")
        elif (KATSURAGI_MIKIRI_COST <= enemy_super_gauge < 100 and dist <= KATSURAGI_MIKIRI_RANGE
                and (attack_timer > 0 or curry_active) and random.random() < 0.035 * skill_chance):
            enemy_super_gauge = enemy_super_gauge - KATSURAGI_MIKIRI_COST
            enemy_katsuragi_mikiri_timer = KATSURAGI_MIKIRI_WINDOW
            enemy_skill_cooldown = 110
            skill_text = "P2 見切り構え！"; skill_text_timer = 40
            print("P2葛城 見切り構え！")
        elif (enemy_katsuragi_barehand and enemy_katsuragi_sword_x is not None
                and abs(enemy_x + 25 - enemy_katsuragi_sword_x) <= KATSURAGI_PICKUP_RANGE
                and (enemy_hp < enemy_max_hp() * 0.45 or random.random() < 0.02 * skill_chance)):
            enemy_katsuragi_plant_timer = 24; enemy_katsuragi_plant_pending = "pickup"
            enemy_skill_cooldown = 90
            skill_text = "P2 刀を拾う！"; skill_text_timer = 45
            print("P2葛城 刀を拾う！")
        elif (not enemy_katsuragi_barehand and KATSURAGI_BAREHAND_COST <= enemy_super_gauge < 100
                and dist > 260 and random.random() < 0.010 * skill_chance):
            enemy_super_gauge = enemy_super_gauge - KATSURAGI_BAREHAND_COST
            enemy_katsuragi_plant_timer = 26; enemy_katsuragi_plant_pending = "plant"
            enemy_skill_cooldown = 200
            skill_text = "P2 素手！ 刀を突き刺した"; skill_text_timer = 55
            print("P2葛城 素手！")
        elif (enemy_katsuragi_barehand and enemy_katsuragi_sword_x is not None
                and abs(enemy_x + 25 - enemy_katsuragi_sword_x) > KATSURAGI_PICKUP_RANGE
                and enemy_hp < enemy_max_hp() * 0.35):
            # HPが減ったら刀の場所まで戻って拾いに行く
            enemy_x = max(0, min(750, enemy_x + (6 if enemy_katsuragi_sword_x > enemy_x + 25 else -6)))
    # つかみ発生判定（ガード中でもつかめる。空中には当たらない）
    if mur_grab_startup > 0 and cutin_timer == 0:
        mur_grab_startup = mur_grab_startup - 1
        if mur_grab_startup == 0 and not game_over and enemy_on_ground and mur_grab_state == "":
            if (0 < (enemy_x - player_x) * facing <= 95
                    and not (enemy_char == "black_jacket" and enemy_komai_armor_timer > 0)):
                # アーマー付与中のKOMAIはつかめない（チャージも中断しない）
                mur_grab_state = "player"
                mur_grab_dir = facing
                mur_grab_timer = 180
                mur_grab_escape = 0.0
                enemy_vx = 0
                skill_text = "つかんだ！ F:攻撃 G:投げる" if two_player else "つかんだ！ J:攻撃 K:投げる"
                skill_text_timer = 70
                print("MURつかみ成功！")
    if enemy_mur_grab_startup > 0 and cutin_timer == 0:
        enemy_mur_grab_startup = enemy_mur_grab_startup - 1
        if enemy_mur_grab_startup == 0 and not game_over and on_ground and mur_grab_state == "":
            edir = -facing
            if (0 < (player_x - enemy_x) * edir <= 95
                    and not (player_char == "black_jacket" and komai_armor_timer > 0)):
                # アーマー付与中のKOMAIはつかめない（チャージも中断しない）
                mur_grab_state = "enemy"
                mur_grab_dir = edir
                mur_grab_timer = 180
                mur_grab_escape = 0.0
                enemy_mur_pummel_timer = 28
                player_vx = 0
                skill_text = "つかまれた！ キー連打で脱出！"
                skill_text_timer = 80
                print("P2 MURつかみ成功！")
    # つかみ中（スマブラ風: つかみ攻撃できる。相手は連打で脱出）
    if mur_grab_state == "player" and not game_over:
        mur_grab_timer = mur_grab_timer - 1
        enemy_x = max(0, min(750, player_x + mur_grab_dir * 58))
        enemy_y = 300
        enemy_velocity_y = 0
        enemy_on_ground = True
        enemy_stun = max(enemy_stun, 5)
        attack_timer = max(attack_timer, 2)
        escape_rate = 0.0 if two_player else 0.10 if training else {"EASY":0.45,"NORMAL":0.65,"HARD":0.95,"ONI":1.30,"INSANE":1.75,"BEAST":2.25}[difficulty]
        mur_grab_escape = mur_grab_escape + escape_rate + (len(p2_pressed) * 10 if two_player else 0)
        if pygame.K_j in pressed_mash:
            mur_pummel_timer = 12
            mur_grab_timer = min(180, mur_grab_timer + 2)
            enemy_hp = max(0, enemy_hp - 3)
            shake = max(shake, 3)
            print("つかみ攻撃！ P2 HP:", enemy_hp)
            if enemy_hp <= 0:
                game_over = True
                mur_grab_state = ""
                print("K.O.!")
        elif pygame.K_k in pressed_mash:
            enemy_hp = max(0, enemy_hp - 14)
            enemy_vx = 11 * mur_grab_dir
            enemy_velocity_y = -8
            enemy_on_ground = False
            enemy_stun = 28
            enemy_hit_heavy = True
            attack_timer = 20
            mur_grab_state = ""
            skill_text = "投げ！"
            skill_text_timer = 45
            print("MUR投げ！ P2 HP:", enemy_hp)
            if enemy_hp <= 0:
                game_over = True
                print("K.O.!")
        elif mur_grab_escape >= 100:
            enemy_vx = 6 * mur_grab_dir
            enemy_stun = 0
            attack_timer = 25
            mur_grab_state = ""
            skill_text = "脱出された！"
            skill_text_timer = 45
            print("敵がつかみから脱出！")
        elif mur_grab_timer <= 0:
            enemy_hp = max(0, enemy_hp - 8)
            enemy_vx = 9 * mur_grab_dir
            enemy_velocity_y = -6
            enemy_on_ground = False
            enemy_stun = 22
            attack_timer = 20
            mur_grab_state = ""
            print("MUR投げ（時間切れ）！ P2 HP:", enemy_hp)
            if enemy_hp <= 0:
                game_over = True
                print("K.O.!")
    elif mur_grab_state == "enemy" and not game_over:
        mur_grab_timer = mur_grab_timer - 1
        player_x = max(0, min(750, enemy_x + mur_grab_dir * 58))
        player_y = 300
        velocity_y = 0
        on_ground = True
        player_stun = max(player_stun, 5)
        mur_grab_escape = mur_grab_escape + 0.25 + len(pressed_mash) * 10
        if two_player and mur_grab_state == "enemy":
            # P2がつかんでいる: ;でつかみ攻撃、:で投げ
            if P2_KEY_PUNCH in p2_pressed:
                mur_pummel_timer = 12
                mur_grab_timer = min(180, mur_grab_timer + 2)
                player_hp = max(0, player_hp - 3)
                shake = max(shake, 3)
                print("P2つかみ攻撃！ P1 HP:", player_hp)
                if player_hp <= 0:
                    game_over = True
                    mur_grab_state = ""
                    print("P1 K.O.!")
            elif P2_KEY_KICK in p2_pressed:
                player_hp = max(0, player_hp - 14)
                player_vx = 11 * mur_grab_dir
                velocity_y = -8
                on_ground = False
                player_stun = 28
                player_hit_heavy = True
                mur_grab_state = ""
                skill_text = "P2 投げ！"
                skill_text_timer = 45
                print("P2 MUR投げ！ P1 HP:", player_hp)
                if player_hp <= 0:
                    game_over = True
                    print("P1 K.O.!")
        elif enemy_mur_pummel_timer > 0:
            enemy_mur_pummel_timer = enemy_mur_pummel_timer - 1
            if enemy_mur_pummel_timer == 0:
                enemy_mur_pummel_timer = 28
                mur_pummel_timer = 12
                player_hp = max(0, player_hp - 3)
                shake = max(shake, 3)
                print("P2つかみ攻撃！ P1 HP:", player_hp)
                if player_hp <= 0:
                    game_over = True
                    mur_grab_state = ""
                    print("P1 K.O.!")
        if mur_grab_state == "enemy" and mur_grab_escape >= 100:
            player_vx = 6 * mur_grab_dir
            player_stun = 0
            enemy_mur_grab_cooldown = 150
            enemy_skill_cooldown = max(enemy_skill_cooldown, 70)
            mur_grab_state = ""
            skill_text = "脱出！"
            skill_text_timer = 45
            print("つかみから脱出！")
        elif mur_grab_state == "enemy" and mur_grab_timer <= 0:
            player_hp = max(0, player_hp - 14)
            player_vx = 11 * mur_grab_dir
            velocity_y = -8
            on_ground = False
            player_stun = 28
            player_hit_heavy = True
            mur_grab_state = ""
            skill_text = "投げられた！"
            skill_text_timer = 45
            print("P2 MUR投げ！ P1 HP:", player_hp)
            if player_hp <= 0:
                game_over = True
                print("P1 K.O.!")
    # 腕剣の一振り判定（振りの真ん中で1回だけ判定。当たれば1.2秒スタン。持続なしでそのまま終わる）
    if mur_sword_thrust_timer > 0 and cutin_timer == 0:
        mur_sword_thrust_timer = mur_sword_thrust_timer - 1
        if mur_sword_thrust_timer == 18 and not mur_sword_hit_done:  # 発生24F
            mur_sword_hit_done = True
            sword_rect = pygame.Rect(player_x + 55 if facing == 1 else player_x - 5 - MUR_SWORD_REACH, player_y - 38, MUR_SWORD_REACH, MUR_SWORD_HEIGHT)
            if sword_rect.colliderect(enemy_rect) and not game_over:
                enemy_guarded = (two_player and p2_guarding) or ((not training) and random.randint(1,100) <= params[difficulty]["guard"] and (enemy_timer < params[difficulty]["interval"] - 10 or difficulty in ("INSANE","BEAST")))
                if enemy_guarded:
                    enemy_hp = max(0, enemy_hp - 3)
                    enemy_guard_timer = 12
                    enemy_vx = 3 * facing
                    print("剣をガードされた！ P2 HP:", enemy_hp)
                else:
                    enemy_hp = max(0, enemy_hp - 9)
                    enemy_stun = MUR_STUN_FRAMES
                    enemy_hit_heavy = True
                    skill_text = "スタン！"
                    skill_text_timer = 60
                    print("剣命中！ 1.2秒スタン P2 HP:", enemy_hp)
                hitstop = 6
                shake = max(shake, 5)
                if enemy_hp <= 0:
                    game_over = True
                    print("K.O.!")
    if enemy_mur_sword_thrust_timer > 0 and cutin_timer == 0:
        enemy_mur_sword_thrust_timer = enemy_mur_sword_thrust_timer - 1
        if enemy_mur_sword_thrust_timer == 18 and not enemy_mur_sword_hit_done:  # 発生24F
            enemy_mur_sword_hit_done = True
            edir = -facing
            sword_rect = pygame.Rect(enemy_x + 55 if edir == 1 else enemy_x - 5 - MUR_SWORD_REACH, enemy_y - 38, MUR_SWORD_REACH, MUR_SWORD_HEIGHT)
            if sword_rect.colliderect(player_rect) and not game_over:
                parried = try_parry()
                blocked = guarding
                if parried or (just_guard and blocked):
                    print("P2の剣を無効化！")
                elif blocked:
                    player_hp = max(0, player_hp - 3)
                    player_guard_hit_timer = 10
                    player_vx = 3 * edir
                    print("P2の剣をガード！ P1 HP:", player_hp)
                else:
                    player_hp = max(0, player_hp - 9)
                    player_stun = MUR_STUN_FRAMES
                    player_hit_heavy = True
                    skill_text = "スタン！"
                    skill_text_timer = 60
                    print("P2剣命中！ 1.2秒スタン P1 HP:", player_hp)
                hitstop = 6
                shake = max(shake, 5)
                if player_hp <= 0:
                    game_over = True
                    print("P1 K.O.!")
    # 超必殺の巨大弾（タイミングよくジャンプすればよけられる）
    if mur_super_ball is not None and cutin_timer == 0:
        bx, by, bdir, b_enemy, b_hit = mur_super_ball
        bx = bx + 9 * bdir
        mur_super_ball[0] = bx
        # 見た目より判定は低め・小さめ。タイミングよくジャンプすれば頭上を越えられる
        ball_rect = pygame.Rect(bx - 42, 318, 84, 72)
        # 巨大弾は通常の飛び道具をかき消して進む
        if curry_active and ball_rect.colliderect(pygame.Rect(curry_x, curry_y, 30, 44)):
            curry_active = False
            spawn_clash_effect(curry_x + 15, curry_y + 15)
        if enemy_curry_active and ball_rect.colliderect(pygame.Rect(enemy_curry_x, enemy_curry_y, 30, 44)):
            enemy_curry_active = False
            spawn_clash_effect(enemy_curry_x + 15, enemy_curry_y + 15)
        for _ball in water_balls[:]:
            if ball_rect.colliderect(pygame.Rect(_ball[0] - 14, _ball[1] - 14, 28, 28)):
                water_balls.remove(_ball)
        for _ball in enemy_water_balls[:]:
            if ball_rect.colliderect(pygame.Rect(_ball[0] - 14, _ball[1] - 14, 28, 28)):
                enemy_water_balls.remove(_ball)
        if not b_hit and not game_over:
            if b_enemy:
                if (player_char == "katana" and not katsuragi_barehand and guarding and not crouching
                        and ball_rect.colliderect(player_rect)):
                    mur_super_ball[2] = -bdir; mur_super_ball[3] = False; mur_super_ball[4] = False
                    player_guard_hit_timer = 14
                    spawn_clash_effect(bx, by)
                    skill_text = "巨大弾を跳ね返し！"; skill_text_timer = 55
                    print("葛城 巨大弾を跳ね返した！")
                elif (mur_barrier_timer > 0 or komai_projectile_null_active()) and ball_rect.colliderect(player_rect.inflate(50, 50)):
                    skill_text = "おっそうだな（バリア破壊）" if mur_barrier_timer > 0 else "飛び道具無効！"
                    mur_barrier_timer = 0
                    mur_super_ball = None
                    spawn_clash_effect(bx, by)
                    skill_text_timer = 60
                    print("バリアで巨大弾を無効化！（バリアは壊れた）")
                elif ball_rect.colliderect(player_rect):
                    mur_super_ball[4] = True
                    parried = try_parry()
                    blocked = guarding
                    dmg = 0 if parried or (just_guard and blocked) else (12 if blocked else 55)
                    player_hp = max(0, player_hp - dmg)
                    player_vx = 0 if parried else (4 if blocked else 12) * bdir
                    player_stun = 0 if parried or blocked else 32
                    player_hit_heavy = not blocked and not parried
                    if blocked and not parried:
                        player_guard_hit_timer = 14
                    elif not parried:
                        velocity_y = -9
                        on_ground = False
                    hitstop = 8
                    shake = 8
                    print("P2巨大弾命中！ P1 HP:", player_hp)
                    if player_hp <= 0:
                        game_over = True
                        print("P1 K.O.!")
            else:
                if (enemy_char == "katana" and not enemy_katsuragi_barehand and not enemy_crouching
                        and ((two_player and p2_guarding) or ((not training) and enemy_sleep_timer == 0
                             and random.randint(1, 100) <= params[difficulty]["guard"]))
                        and ball_rect.colliderect(enemy_rect)):
                    mur_super_ball[2] = -bdir; mur_super_ball[3] = True; mur_super_ball[4] = False
                    enemy_guard_timer = 14
                    spawn_clash_effect(bx, by)
                    skill_text = "P2 巨大弾を跳ね返し！"; skill_text_timer = 55
                    print("P2葛城 巨大弾を跳ね返した！")
                elif (enemy_mur_barrier_timer > 0 or komai_projectile_null_active(enemy=True)) and ball_rect.colliderect(enemy_rect.inflate(50, 50)):
                    enemy_mur_barrier_timer = 0
                    mur_super_ball = None
                    spawn_clash_effect(bx, by)
                    print("P2バリアで巨大弾を無効化！（バリアは壊れた）")
                elif ball_rect.colliderect(enemy_rect):
                    mur_super_ball[4] = True
                    enemy_guarded = (two_player and p2_guarding) or ((not training) and random.randint(1,100) <= params[difficulty]["guard"])
                    dmg = 12 if enemy_guarded else 55
                    enemy_hp = max(0, enemy_hp - dmg)
                    enemy_vx = (4 if enemy_guarded else 12) * bdir
                    enemy_stun = 0 if enemy_guarded else 32
                    enemy_hit_heavy = not enemy_guarded
                    if enemy_guarded:
                        enemy_guard_timer = 14
                    else:
                        enemy_velocity_y = -9
                        enemy_on_ground = False
                    hitstop = 8
                    shake = 8
                    print("巨大弾命中！ P2 HP:", enemy_hp)
                    if enemy_hp <= 0:
                        game_over = True
                        print("K.O.!")
        if mur_super_ball is not None and (bx < -80 or bx > 880):
            mur_super_ball = None
    # フラッグアタック: 振り下ろし判定（中段・しゃがみガード不可）
    if flag_timer > 0 and cutin_timer == 0:
        flag_timer = flag_timer - 1
        if flag_timer == 16 and not flag_hit_done:
            flag_hit_done = True
            flag_rect = pygame.Rect(player_x + 35 if facing == 1 else player_x - 125, player_y - 35, 140, 120)
            if flag_rect.colliderect(enemy_rect):
                enemy_guarded = (two_player and p2_guarding and not p2_crouching) or ((not training) and not enemy_crouching and random.randint(1,100) <= params[difficulty]["guard"])
                dmg = player_damage(5 if enemy_guarded else 24)
                enemy_hp = max(0, enemy_hp - dmg)
                enemy_vx = (3 if enemy_guarded else 9) * facing
                enemy_stun = 0 if enemy_guarded else 30
                enemy_hit_heavy = not enemy_guarded
                if enemy_guarded:
                    enemy_guard_timer = 14
                hitstop = 6
                shake = 6
                print("フラッグアタック命中！ P2 HP:", enemy_hp)
                if enemy_hp <= 0:
                    game_over = True
                    print("K.O.!")
    # 超必殺: ステージ全体にカレーを降らせる（追尾弾込みでほぼ必中、最大14ヒット）
    if super_timer > 0:
        super_timer = super_timer - 1
        if super_timer % 3 == 0:
            for _ in range(3):
                curry_rain.append([random.randint(10, 790), random.randint(-90, -20), random.uniform(-1, 1), random.uniform(9, 13)])
            curry_rain.append([enemy_x + random.randint(-15, 65), random.randint(-70, -20), 0, 12])
    if curry_rain:
        for drop in curry_rain[:]:
            drop[0] = drop[0] + drop[2]
            drop[1] = drop[1] + drop[3]
            drop_rect = pygame.Rect(drop[0] - 14, drop[1] - 14, 28, 34)
            if (enemy_mur_barrier_timer > 0 or komai_projectile_null_active(enemy=True)) and drop_rect.colliderect(enemy_rect.inflate(40, 40)):
                curry_rain.remove(drop)
                continue
            if super_hits < 14 and not game_over and drop_rect.colliderect(enemy_rect):
                blocked = (two_player and p2_guarding) or ((not training) and random.randint(1,100) <= 25)
                dmg = player_damage(1 if blocked else 3)
                enemy_hp = max(0, enemy_hp - dmg)
                enemy_stun = max(enemy_stun, 8 if blocked else 13)
                enemy_hit_heavy = False
                if blocked:
                    enemy_guard_timer = 8
                super_hits = super_hits + 1
                curry_rain.remove(drop)
                if enemy_hp <= 0:
                    game_over = True
                    print("K.O.!")
                continue
            if drop[1] > 392:
                curry_rain.remove(drop)
    # 敵フラッグアタック判定（中段・しゃがみガード不可。パリイと立ちガードで対処できる）
    if enemy_flag_timer > 0 and cutin_timer == 0:
        enemy_flag_timer = enemy_flag_timer - 1
        if enemy_flag_timer == 16 and not enemy_flag_hit_done:
            enemy_flag_hit_done = True
            edir = -facing
            eflag_rect = pygame.Rect(enemy_x + 35 if edir == 1 else enemy_x - 125, enemy_y - 35, 140, 120)
            if eflag_rect.colliderect(player_rect):
                parried = try_parry()
                blocked = guarding and not crouching
                dmg = 0 if parried else enemy_damage(5 if blocked else 24)
                player_hp = max(0, player_hp - dmg)
                player_vx = 0 if parried else (3 if blocked else 9) * edir
                player_stun = 0 if (parried or blocked) else 30
                player_hit_heavy = not blocked and not parried
                if blocked and not parried:
                    player_guard_hit_timer = 10
                hitstop = 6
                shake = 6
                print("P2フラッグアタック命中！ P1 HP:", player_hp)
                if player_hp <= 0:
                    player_hp = 0
                    game_over = True
                    print("P1 K.O.!")
    # 敵超必殺: カレーの雨（プレイヤー側と同じ最大14ヒット。ガードで軽減できる）
    if enemy_super_timer > 0:
        enemy_super_timer = enemy_super_timer - 1
        if enemy_super_timer % 3 == 0:
            for _ in range(3):
                enemy_curry_rain.append([random.randint(10, 790), random.randint(-90, -20), random.uniform(-1, 1), random.uniform(9, 13)])
            enemy_curry_rain.append([player_x + random.randint(-15, 65), random.randint(-70, -20), 0, 12])
    if enemy_curry_rain:
        for drop in enemy_curry_rain[:]:
            drop[0] = drop[0] + drop[2]
            drop[1] = drop[1] + drop[3]
            drop_rect = pygame.Rect(drop[0] - 14, drop[1] - 14, 28, 34)
            if (mur_barrier_timer > 0 or komai_projectile_null_active()) and drop_rect.colliderect(player_rect.inflate(40, 40)):
                enemy_curry_rain.remove(drop)
                continue
            if enemy_super_hits < 14 and not game_over and drop_rect.colliderect(player_rect):
                blocked = guarding
                dmg = enemy_damage(1 if blocked else 3)
                player_hp = max(0, player_hp - dmg)
                player_stun = max(player_stun, 8 if blocked else 13)
                player_hit_heavy = False
                if blocked:
                    player_guard_hit_timer = 8
                enemy_super_hits = enemy_super_hits + 1
                enemy_curry_rain.remove(drop)
                if player_hp <= 0:
                    player_hp = 0
                    game_over = True
                    print("P1 K.O.!")
                continue
            if drop[1] > 392:
                enemy_curry_rain.remove(drop)
    if training:
        super_gauge = 100

    # --- P2人間操作（2P VS）: 通常技・飛び道具・固有スキル・超必殺 ---
    # ;パンチ :キック ]飛び道具(長押しチャージ) O=U必殺 P=I必殺 @=O必殺 /コマファイアー Enter超必殺
    # YAJUはO=ビースト P=アイスティー。右Shift+;・:=強攻撃、J左 Kガード Iジャンプ L右 ¥しゃがみ
    if two_player:
        # P2通常技はP1と同じく「硬直中に押しておけば硬直明けに出る」方式。
        # コンボのキャンセル硬直（4F）中に次の技を押しても捨てられない。押しっぱなし連打はしない。
        _p2_punch_held = bool(keys[P2_KEY_PUNCH]) or ";" in p2_symbol_held
        _p2_kick_held = bool(keys[P2_KEY_KICK]) or ":" in p2_symbol_held
        if not _p2_punch_held:
            p2_punch_pressed = False
        if not _p2_kick_held:
            p2_kick_pressed = False
        _p2_punch = _p2_punch_held and not p2_punch_pressed
        _p2_kick = _p2_kick_held and not p2_kick_pressed
        _p2_proj = P2_KEY_PROJECTILE in p2_pressed
        _p2_proj_held = bool(keys[P2_KEY_PROJECTILE]) or "]" in p2_symbol_held
        _p2_u = pygame.K_o in p2_pressed
        _p2_i = pygame.K_p in p2_pressed
        _p2_o = P2_KEY_SPECIAL_O in p2_pressed
        _p2_m = pygame.K_SLASH in p2_pressed
        _p2_super = pygame.K_RETURN in p2_pressed or pygame.K_KP_ENTER in p2_pressed
        _p2_super2 = _p2_i  # YAJUのアイスティーはP（I必殺キー）
        _edir = -facing
        _p2_busy = (enemy_komai_busy or enemy_gt_busy or enemy_kmr_busy or enemy_flag_timer > 0
                    or enemy_mur_grab_startup > 0 or enemy_komai_counter_timer > 0)
        _p2_can = (intro_timer == 0 and cutin_timer == 0 and not game_over and enemy_stun == 0
                   and enemy_sleep_timer == 0 and mur_grab_state == ""
                   and gaki_snapshot.get("mur_grab_state", "") == "" and not _p2_busy)
        p2_cancel_ready = (p2_route["cancel_window"] > 0 and p2_attack_timer > 0
                           and p2_attack_kind in ATTACKS)
        _p2_can_skill = _p2_can and (p2_attack_timer == 0 or p2_cancel_ready) and enemy_on_ground and not p2_crouching and not p2_guarding
        if _p2_super and enemy_char == "long_coat" and intro_timer == 0 and cutin_timer == 0 and not game_over:
            p2_super_buffer = 24
        elif p2_super_buffer > 0:
            p2_super_buffer = p2_super_buffer - 1
        # KOMAI: ]長押しチャージ（放つとアーマー付きガード貫通。溜め中被弾で中断は後処理、アーマー付与中は中断しない）
        if enemy_char == "black_jacket" and intro_timer == 0 and cutin_timer == 0 and not game_over and mur_grab_state == "":
            if (_p2_proj_held and enemy_komai_charge_release_timer == 0 and enemy_komai_breathless_timer == 0
                    and enemy_komai_tackle_timer == 0 and enemy_komai_cola_timer == 0 and enemy_stun == 0
                    and enemy_sleep_timer == 0 and enemy_on_ground and not p2_crouch_held and not p2_guard_held
                    and (p2_attack_timer == 0 or enemy_komai_charge_frames > 0 or p2_cancel_ready)):
                if p2_cancel_ready and enemy_komai_charge_frames == 0:
                    consume_combo_cancel(p2_route)
                enemy_komai_charge_frames = min(KOMAI_CHARGE_MAX, enemy_komai_charge_frames + 1)
                p2_attack_timer = max(p2_attack_timer, 2)
                p2_attack_total = max(p2_attack_total, 2)
                p2_attack_kind = "komai_charge"
                enemy_attack_kind = "komai_charge"
                _p2_release = enemy_komai_charge_frames >= KOMAI_CHARGE_MAX
            else:
                # P1と同じ修正: 動けない状態で離しても出ず、溜めた分も消える
                _p2_can_release = (enemy_stun == 0 and enemy_sleep_timer == 0 and enemy_on_ground
                                   and not p2_crouch_held and not p2_guard_held
                                   and enemy_komai_breathless_timer == 0
                                   and enemy_komai_tackle_timer == 0
                                   and enemy_komai_cola_timer == 0
                                   and (p2_attack_timer == 0 or p2_attack_kind == "komai_charge"))
                _p2_release = not _p2_proj_held and _p2_can_release
                if enemy_komai_charge_frames > 0 and not _p2_can_release:
                    enemy_komai_charge_frames = 0
                    print("P2 KOMAIチャージ消滅（動けない状態のため）")
            if enemy_komai_charge_frames > 0 and _p2_release:
                enemy_komai_charge_damage = int(round(18 + enemy_komai_charge_frames * 0.45))
                enemy_komai_fatigue = min(100.0, enemy_komai_fatigue + 4 + enemy_komai_charge_frames / 14)
                enemy_komai_charge_frames = 0
                enemy_komai_charge_release_timer = 20
                enemy_komai_charge_hit_done = False
                p2_attack_timer = 30
                p2_attack_total = 30
                p2_attack_kind = "komai_charge_release"
                enemy_attack_kind = "komai_charge_release"
                skill_text = "P2 チャージアタック！"
                skill_text_timer = 45
                print("P2 KOMAIチャージアタック！ 威力", enemy_komai_charge_damage)
        # 固有スキル
        if _p2_can_skill and enemy_komai_charge_frames == 0:
            if enemy_char == "blue_glasses":
                if _p2_u and enemy_parry_cooldown == 0 and enemy_super_gauge >= PARRY_COST:
                    enemy_super_gauge = enemy_super_gauge - PARRY_COST
                    enemy_parry_timer = 16
                    enemy_parry_cooldown = 45
                    p2_attack_timer = 22; p2_attack_total = 22; p2_attack_kind = "parry"; enemy_attack_kind = "parry"
                    skill_text = "P2 PARRY"; skill_text_timer = 35
                elif _p2_i and enemy_flag_cooldown == 0 and enemy_super_gauge >= FLAG_COST:
                    enemy_super_gauge = enemy_super_gauge - FLAG_COST
                    enemy_flag_timer = 42; enemy_flag_hit_done = False; enemy_flag_cooldown = 75
                    p2_attack_timer = 42; p2_attack_total = 42; p2_attack_kind = "flag"; enemy_attack_kind = "flag"
                    skill_text = "P2 FLAG ATTACK!"; skill_text_timer = 55
                elif _p2_o and enemy_super_gauge >= CURRY_FIST_COST:
                    enemy_super_gauge = enemy_super_gauge - CURRY_FIST_COST
                    enemy_curry_fist_timer = 300
                    p2_attack_timer = 20; p2_attack_total = 20; p2_attack_kind = "curry_fist"; enemy_attack_kind = "curry_fist"
                    skill_text = "P2 カレー拳強化!"; skill_text_timer = 75
                elif _p2_super and enemy_super_gauge >= 100:
                    enemy_super_gauge = 0
                    cutin_timer = CUTIN_FRAMES; cutin_owner = "enemy"; enemy_super_hits = 0
                    enemy_curry_pose_timer = 55
                    p2_attack_timer = 55; p2_attack_total = 55; p2_attack_kind = "super"; enemy_attack_kind = "super"
                    print("P2超必殺 カレーマシンガン！")
            elif enemy_char == "white_tshirt":
                if _p2_u and enemy_mur_grab_cooldown == 0 and enemy_super_gauge >= MUR_COST:
                    enemy_super_gauge = enemy_super_gauge - MUR_COST
                    enemy_mur_grab_startup = 18; enemy_mur_grab_cooldown = 80
                    p2_attack_timer = 40; p2_attack_total = 40; p2_attack_kind = "mur_grab"; enemy_attack_kind = "mur_grab"
                    skill_text = "P2 つかみ！"; skill_text_timer = 35
                elif _p2_i and enemy_mur_sword_thrust_timer == 0 and enemy_super_gauge >= MUR_COST:
                    enemy_super_gauge = enemy_super_gauge - MUR_COST
                    enemy_mur_sword_thrust_timer = 42; enemy_mur_sword_hit_done = False
                    p2_attack_timer = 42; p2_attack_total = 42; p2_attack_kind = "mur_sword"; enemy_attack_kind = "mur_sword"
                    skill_text = "P2 ぶち込んでやるぜ！"; skill_text_timer = 60
                elif _p2_o and enemy_mur_barrier_timer == 0 and enemy_super_gauge >= MUR_COST:
                    enemy_super_gauge = enemy_super_gauge - MUR_COST
                    enemy_mur_barrier_timer = 240
                    p2_attack_timer = 24; p2_attack_total = 24; p2_attack_kind = "mur_barrier"; enemy_attack_kind = "mur_barrier"
                    skill_text = "P2 おっそうだな"; skill_text_timer = 60
                elif _p2_super and enemy_super_gauge >= 100:
                    enemy_super_gauge = 0
                    cutin_timer = CUTIN_FRAMES; cutin_owner = "enemy"; enemy_curry_pose_timer = 55
                    p2_attack_timer = 55; p2_attack_total = 55; p2_attack_kind = "mur_super"; enemy_attack_kind = "mur_super"
                    print("P2超必殺 嘘つけ絶対見てたゾ！")
            elif enemy_char == "black_jacket":
                if _p2_m and enemy_super_gauge >= KOMAI_FIRE_COST:
                    enemy_super_gauge = enemy_super_gauge - KOMAI_FIRE_COST
                    enemy_komai_fire_timer = 75
                    enemy_komai_fatigue = min(100.0, enemy_komai_fatigue + 6)
                    p2_attack_timer = 75; p2_attack_total = 75; p2_attack_kind = "komai_fire"; enemy_attack_kind = "komai_fire"
                    skill_text = "P2 コマファイアー！"; skill_text_timer = 55
                elif _p2_u and enemy_komai_counter_cooldown == 0 and enemy_super_gauge >= KOMAI_COUNTER_COST:
                    enemy_super_gauge = enemy_super_gauge - KOMAI_COUNTER_COST
                    enemy_komai_counter_timer = 20; enemy_komai_counter_cooldown = 70
                    enemy_komai_fatigue = min(100.0, enemy_komai_fatigue + 2.5)
                    p2_attack_timer = 26; p2_attack_total = 26; p2_attack_kind = "komai_counter"; enemy_attack_kind = "komai_counter"
                    skill_text = "P2 カウンター構え！"; skill_text_timer = 35
                elif _p2_i and enemy_super_gauge >= KOMAI_COLA_COST:
                    enemy_super_gauge = enemy_super_gauge - KOMAI_COLA_COST
                    enemy_komai_cola_timer = 45
                    p2_attack_timer = 45; p2_attack_total = 45; p2_attack_kind = "komai_cola"; enemy_attack_kind = "komai_cola"
                    skill_text = "P2 コーラを飲む…"; skill_text_timer = 45
                elif _p2_o and enemy_komai_armor_timer == 0 and enemy_super_gauge >= KOMAI_ARMOR_COST:
                    enemy_super_gauge = enemy_super_gauge - KOMAI_ARMOR_COST
                    enemy_komai_armor_timer = KOMAI_ARMOR_FRAMES
                    frame_enemy_armor = True  # 付与したフレームから全ての攻撃でひるまない
                    enemy_komai_fatigue = min(100.0, enemy_komai_fatigue + 2.5)
                    p2_attack_timer = 20; p2_attack_total = 20; p2_attack_kind = "komai_armor"; enemy_attack_kind = "komai_armor"
                    skill_text = "P2 スーパーアーマー付与！"; skill_text_timer = 70
                elif _p2_super and enemy_super_gauge >= 100:
                    enemy_super_gauge = 0
                    cutin_timer = CUTIN_FRAMES; cutin_owner = "enemy"
                    p2_attack_timer = 55; p2_attack_total = 55; p2_attack_kind = "komai_super"; enemy_attack_kind = "komai_super"
                    print("P2超必殺 ショルダータックル！")
            elif enemy_char == "beige_coat":
                if _p2_u and enemy_super_gauge >= GT_DRILL_COST:
                    enemy_super_gauge = enemy_super_gauge - GT_DRILL_COST
                    enemy_gt_drill_timer = 38; enemy_gt_drill_dir = _edir; enemy_gt_drill_hit_done = False
                    p2_attack_timer = 42; p2_attack_total = 42; p2_attack_kind = "gt_drill"; enemy_attack_kind = "gt_drill"
                    skill_text = "P2 GTドリル！"; skill_text_timer = 40
                elif _p2_i and enemy_super_gauge >= GT_DRUM_COST:
                    enemy_super_gauge = enemy_super_gauge - GT_DRUM_COST
                    enemy_gt_drum_timer = 48
                    p2_attack_timer = 48; p2_attack_total = 48; p2_attack_kind = "gt_drum"; enemy_attack_kind = "gt_drum"
                    skill_text = "P2 ドラム！"; skill_text_timer = 45
                elif _p2_o and enemy_super_gauge >= GT_DROPKICK_COST:
                    enemy_super_gauge = enemy_super_gauge - GT_DROPKICK_COST
                    enemy_gt_dropkick_timer = 34; enemy_gt_dropkick_dir = _edir; enemy_gt_dropkick_hit_done = False
                    enemy_velocity_y = -9; enemy_on_ground = False
                    p2_attack_timer = 40; p2_attack_total = 40; p2_attack_kind = "gt_dropkick"; enemy_attack_kind = "gt_dropkick"
                    skill_text = "P2 ドロップキック！"; skill_text_timer = 45
                elif _p2_super and enemy_super_gauge >= 100:
                    enemy_super_gauge = 0
                    cutin_timer = CUTIN_FRAMES; cutin_owner = "enemy"
                    p2_attack_timer = 55; p2_attack_total = 55; p2_attack_kind = "gt_super"; enemy_attack_kind = "gt_super"
                    print("P2超必殺 影分身！")
            elif enemy_char == "long_coat":
                if _p2_u and enemy_super_gauge >= KMR_LIGHTNING_COST:
                    enemy_super_gauge = enemy_super_gauge - KMR_LIGHTNING_COST
                    enemy_kmr_lightning_timer = 38; enemy_kmr_lightning_x = player_x + 25
                    p2_attack_timer = 42; p2_attack_total = 42; p2_attack_kind = "kmr_lightning"; enemy_attack_kind = "kmr_lightning"
                    skill_text = "P2 稲妻！"; skill_text_timer = 45
                elif _p2_i and enemy_kmr_counter_timer == 0 and enemy_super_gauge >= KMR_COUNTER_COST:
                    enemy_super_gauge = enemy_super_gauge - KMR_COUNTER_COST
                    enemy_kmr_counter_timer = 28
                    p2_attack_timer = 28; p2_attack_total = 28; p2_attack_kind = "kmr_counter"; enemy_attack_kind = "kmr_counter"
                    skill_text = "P2 カウンター構え！"; skill_text_timer = 40
            elif enemy_char == "blue_suit":
                # YAJUの超必殺2つは O=ビースト / P=アイスティー（Enterではない）
                if enemy_super_gauge >= 100 and (_p2_u or _p2_i):
                    if enemy_yaju_beast:
                        skill_text = "P2 ビースト化中は使えない（戻れない）"; skill_text_timer = 50
                    else:
                        enemy_super_gauge = 0
                        cutin_timer = CUTIN_FRAMES; cutin_owner = "enemy"
                        cutin_kind = "beast" if _p2_u else "ice_tea"
                        p2_attack_timer = 55; p2_attack_total = 55
                        p2_attack_kind = "yaju_beast" if _p2_u else "yaju_ice_tea"
                        enemy_attack_kind = p2_attack_kind
                        print("P2超必殺", "ビースト！" if _p2_u else "アイスティー！")
            elif enemy_char == "katana":
                if _p2_u and enemy_super_gauge >= KATSURAGI_MIKIRI_COST:
                    enemy_super_gauge = enemy_super_gauge - KATSURAGI_MIKIRI_COST
                    enemy_katsuragi_mikiri_timer = KATSURAGI_MIKIRI_WINDOW
                    p2_attack_timer = 22; p2_attack_total = 22
                    p2_attack_kind = "katsuragi_mikiri"; enemy_attack_kind = "katsuragi_mikiri"
                    skill_text = "P2 見切り構え！"; skill_text_timer = 40
                elif _p2_i:
                    if enemy_katsuragi_barehand:
                        if enemy_katsuragi_sword_x is not None and abs(enemy_x + 25 - enemy_katsuragi_sword_x) <= KATSURAGI_PICKUP_RANGE:
                            enemy_katsuragi_plant_timer = 24; enemy_katsuragi_plant_pending = "pickup"
                            p2_attack_timer = 24; p2_attack_total = 24
                            p2_attack_kind = "katsuragi_pickup"; enemy_attack_kind = "katsuragi_pickup"
                            skill_text = "P2 刀を拾う！"; skill_text_timer = 45
                        else:
                            skill_text = "P2 刀が遠い…刀の近くでPを押して拾う"; skill_text_timer = 55
                    elif enemy_super_gauge >= KATSURAGI_BAREHAND_COST:
                        enemy_super_gauge = enemy_super_gauge - KATSURAGI_BAREHAND_COST
                        enemy_katsuragi_plant_timer = 26; enemy_katsuragi_plant_pending = "plant"
                        p2_attack_timer = 26; p2_attack_total = 26
                        p2_attack_kind = "katsuragi_plant"; enemy_attack_kind = "katsuragi_plant"
                        skill_text = "P2 素手！ 刀を突き刺した"; skill_text_timer = 55
                elif _p2_super and enemy_super_gauge >= 100:
                    if enemy_katsuragi_barehand:
                        skill_text = "P2 素手中は超必殺が出せない（刀を拾って）"; skill_text_timer = 55
                    else:
                        enemy_super_gauge = 0
                        cutin_timer = CUTIN_FRAMES; cutin_owner = "enemy"
                        p2_attack_timer = 55; p2_attack_total = 55
                        p2_attack_kind = "katsuragi_super"; enemy_attack_kind = "katsuragi_super"
                        print("P2超必殺 動くと当たらないだろ！？（Enter長押しでチャージ）")
            elif enemy_char == "spear":
                if _p2_o:
                    if enemy_kbtit_barehand:
                        if enemy_kbtit_spear is not None and enemy_kbtit_spear[3] == "stuck" and abs(enemy_x + 25 - enemy_kbtit_spear[0]) <= KBTIT_PICKUP_RANGE:
                            enemy_kbtit_plant_timer = 24; enemy_kbtit_plant_pending = "pickup"
                            p2_attack_timer = 24; p2_attack_total = 24
                            p2_attack_kind = "kbtit_pickup"; enemy_attack_kind = "kbtit_pickup"
                            skill_text = "P2 槍を拾う！"; skill_text_timer = 45
                        elif enemy_kbtit_spear is not None and enemy_kbtit_spear[3] == "fly":
                            skill_text = "P2 槍が飛んでる…刺さるまで待って"; skill_text_timer = 50
                        else:
                            skill_text = "P2 槍が遠い…槍の近くで@を押して拾う"; skill_text_timer = 55
                    elif enemy_kbtit_spear is None:
                        enemy_kbtit_plant_timer = 26; enemy_kbtit_plant_pending = "plant"
                        p2_attack_timer = 26; p2_attack_total = 26
                        p2_attack_kind = "kbtit_plant"; enemy_attack_kind = "kbtit_plant"
                        skill_text = "P2 素手！ 槍を突き刺した（黒閃3%）"; skill_text_timer = 60
                elif enemy_kbtit_barehand and (_p2_u or _p2_i or _p2_super):
                    skill_text = "P2 素手中は槍技・超必殺が出せない（槍を拾って）"; skill_text_timer = 55
                elif _p2_u and not enemy_kbtit_barehand and enemy_kbtit_spear is None and enemy_super_gauge >= KBTIT_THROW_COST:
                    enemy_super_gauge = enemy_super_gauge - KBTIT_THROW_COST
                    enemy_kbtit_spear = [enemy_x + 25 + _edir * 55, 318, _edir, "fly", 0]
                    enemy_kbtit_barehand = True
                    p2_attack_timer = 34; p2_attack_total = 34
                    p2_attack_kind = "kbtit_throw"; enemy_attack_kind = "kbtit_throw"
                    skill_text = "P2 槍投げ！ 素手になった"; skill_text_timer = 55
                elif _p2_i and not enemy_kbtit_barehand and enemy_kbtit_spin_timer == 0 and enemy_super_gauge >= KBTIT_SPIN_COST:
                    enemy_super_gauge = enemy_super_gauge - KBTIT_SPIN_COST
                    enemy_kbtit_spin_timer = 150
                    p2_attack_timer = 150; p2_attack_total = 150
                    p2_attack_kind = "kbtit_spin"; enemy_attack_kind = "kbtit_spin"
                    skill_text = "P2 槍大回転！"; skill_text_timer = 60
                elif _p2_super and not enemy_kbtit_barehand and enemy_super_gauge >= 100:
                    enemy_super_gauge = 0
                    cutin_timer = CUTIN_FRAMES; cutin_owner = "enemy"; cutin_kind = "kbtit_super"
                    enemy_super_timer = 0; enemy_curry_rain = []  # カレーライスは出さない（金槍のみ）
                    enemy_kbtit_super_timer = 240; enemy_kbtit_super_hits = 0
                    p2_attack_timer = 240; p2_attack_total = 240
                    p2_attack_kind = "kbtit_super"; enemy_attack_kind = "kbtit_super"
                    print("P2超必殺 おじさんだと盾に！")
            elif enemy_char == "gym":
                if enemy_hideshi_rage:
                    if _p2_u or _p2_i or _p2_o or _p2_super:
                        skill_text = "P2 怒りモードでは必殺技が出せない！"; skill_text_timer = 50
                elif _p2_u and enemy_hideshi_buster_timer == 0 and enemy_super_gauge >= HIDESHI_BUSTER_COST:
                    enemy_super_gauge = enemy_super_gauge - HIDESHI_BUSTER_COST
                    enemy_hideshi_buster_timer = 50
                    p2_attack_timer = 50; p2_attack_total = 50
                    p2_attack_kind = "hideshi_buster"; enemy_attack_kind = "hideshi_buster"
                    skill_text = "P2 やめちくりバスター！"; skill_text_timer = 70
            elif enemy_char == "gray_hoodie":
                if _p2_u or _p2_i or _p2_o or _p2_m or _p2_super:
                    p2_attack_timer = 14; p2_attack_total = 14; p2_attack_kind = "gaki_mirror"; enemy_attack_kind = "gaki_mirror"
                    enemy_mirror_pose_timer = max(enemy_mirror_pose_timer, 14)
        # KMR超必殺はゲージ1/5から、しゃがみ・ガード中からでも（入力バッファ付き）
        if (enemy_char == "long_coat" and p2_super_buffer > 0 and intro_timer == 0 and cutin_timer == 0
                and not game_over and enemy_stun == 0 and enemy_sleep_timer == 0 and (p2_attack_timer == 0 or p2_cancel_ready)
                and enemy_on_ground and mur_grab_state == "" and not enemy_kmr_busy
                and enemy_super_gauge >= KMR_SUPER_MIN_GAUGE):
            p2_super_buffer = 0
            _ratio = min(1.0, enemy_super_gauge / 100)
            enemy_kmr_barrage_max_hits = max(2, int(round(KMR_BARRAGE_MAX_HITS * _ratio)))
            enemy_super_gauge = 0
            cutin_timer = CUTIN_FRAMES; cutin_owner = "enemy"
            p2_attack_timer = 55; p2_attack_total = 55; p2_attack_kind = "kmr_super"; enemy_attack_kind = "kmr_super"
            print("P2超必殺 なめてんじゃねーぞ！", enemy_kmr_barrage_max_hits, "発")
        # 飛び道具（KOMAIはチャージ、MURは水玉2連、それ以外はカレーバースト）
        if (_p2_proj and enemy_char != "black_jacket" and not (enemy_char == "gym" and enemy_hideshi_rage) and not (enemy_char == "katana" and enemy_katsuragi_barehand) and not (enemy_char == "spear" and enemy_kbtit_barehand) and _p2_can and (p2_attack_timer == 0 or p2_cancel_ready)
                and not p2_guarding and not p2_crouching and p2_curry_cooldown == 0
                and not enemy_curry_active and not enemy_water_balls):
            if p2_cancel_ready:
                consume_combo_cancel(p2_route)
                p2_attack_timer = 0
            enemy_curry_pose_timer = 24
            p2_attack_kind = "curry"; enemy_attack_kind = "curry"
            if enemy_char == "white_tshirt":
                p2_curry_cooldown = 62
                enemy_water_balls.append([enemy_x + 25 + _edir * 45, enemy_y + 15, _edir, 8])
                enemy_water_balls.append([enemy_x + 25 + _edir * 45, enemy_y + 15, _edir, 24])
                print("P2の便乗バースト!")
            else:
                p2_curry_cooldown = 90 if enemy_char == "spear" else 78 if enemy_char == "katana" else 60
                enemy_curry_active = True
                enemy_curry_owner_char = enemy_char
                enemy_curry_direction = _edir
                if enemy_char == "blue_glasses":
                    enemy_curry_x = enemy_x + 25 + _edir * 30 - 15
                    enemy_curry_y = enemy_y - 38
                else:
                    enemy_curry_x = enemy_x + 50 if _edir == 1 else enemy_x - 30
                    enemy_curry_y = enemy_y - 40
                print("P2の斬撃波!" if enemy_char == "katana" else "P2のカレーバースト!")
        # 通常技 SF方式: 発生後に判定。硬直中の入力はバッファ、ターゲットだけ硬直中断できる
        _p2_execute = None
        if p2_pending_timer > 0 and cutin_timer == 0:
            if (enemy_stun > 0 and not frame_enemy_armor) or game_over or mur_grab_state != "":
                p2_pending_kind = ""; p2_pending_timer = 0
            else:
                p2_pending_timer = p2_pending_timer - 1
                if p2_pending_timer == 0 and p2_pending_kind:
                    _p2_execute = p2_pending_kind
                    p2_pending_kind = ""
        _p2_start_kind = None
        _p2_start_target = False
        if _p2_can and not p2_guarding and enemy_komai_charge_frames == 0 and (_p2_punch or _p2_kick):
            _heavy = keys[pygame.K_RSHIFT]
            _fwd = p2_right_held if _edir == 1 else p2_left_held
            _back = p2_left_held if _edir == 1 else p2_right_held
            if _p2_punch:
                if not enemy_on_ground:
                    _kind = "air_punch" if not p2_jump_used else None
                elif p2_crouching:
                    _kind = "crouch_punch"
                elif _heavy:
                    _kind = "heavy_punch"
                elif _fwd and ((enemy_step_window > 0 and enemy_dash_direction == _edir)
                               or "forward_punch" in target_next_options(enemy_char, p2_route["history"])):
                    _kind = "forward_punch"
                elif _back:
                    _kind = "back_punch"
                else:
                    _kind = "light_punch"
            else:
                if not enemy_on_ground:
                    _kind = ("dive_kick" if p2_crouch_held else "jump_kick") if not p2_jump_used else None
                elif p2_crouching:
                    _kind = "crouch_kick"
                elif _heavy:
                    _kind = "heavy_kick"
                elif _fwd and ((enemy_step_window > 0 and enemy_dash_direction == _edir)
                               or "forward_kick" in target_next_options(enemy_char, p2_route["history"])):
                    _kind = "forward_kick"
                elif _back:
                    _kind = "back_kick"
                else:
                    _kind = "light_kick"
            if _kind:
                if _p2_punch:
                    p2_punch_pressed = True
                else:
                    p2_kick_pressed = True
                if (p2_pending_timer == 0 and p2_attack_timer > 0 and p2_route["window"] > 0
                        and _kind in target_next_options(enemy_char, p2_route["history"])):
                    _p2_start_kind = _kind; _p2_start_target = True
                elif p2_attack_timer == 0 and p2_pending_timer == 0:
                    _p2_start_kind = _kind
                elif p2_attack_kind in ATTACKS or p2_attack_timer == 0:
                    p2_buffered_kind = _kind; p2_buffer_timer = COMBO_INPUT_BUFFER_FRAMES
        if _p2_start_kind is None and p2_buffered_kind and p2_pending_timer == 0 and _p2_can:
            if (p2_attack_timer > 0 and p2_route["window"] > 0
                    and p2_buffered_kind in target_next_options(enemy_char, p2_route["history"])):
                _p2_start_kind = p2_buffered_kind; _p2_start_target = True
                p2_buffered_kind = ""; p2_buffer_timer = 0
            elif p2_attack_timer == 0:
                _p2_start_kind = p2_buffered_kind
                p2_buffered_kind = ""; p2_buffer_timer = 0
        if _p2_start_kind is not None:
            _startup = normal_startup(enemy_char, _p2_start_kind, enemy_yaju_beast,
                                      target=_p2_start_target,
                                      speed_up=enemy_komai_speed_timer > 0,
                                      barehand=(enemy_katsuragi_barehand or enemy_kbtit_barehand), slow=enemy_slow_timer > 0)
            p2_pending_kind = _p2_start_kind
            p2_pending_timer = _startup
            p2_attack_timer = _startup + normal_recovery(enemy_char, _p2_start_kind,
                                                         speed_up=enemy_komai_speed_timer > 0,
                                                         barehand=(enemy_katsuragi_barehand or enemy_kbtit_barehand), slow=enemy_slow_timer > 0)
            p2_attack_total = p2_attack_timer
            p2_attack_kind = _p2_start_kind; enemy_attack_kind = _p2_start_kind
            if enemy_char == "black_jacket":
                enemy_komai_fatigue = min(100.0, enemy_komai_fatigue + KOMAI_FATIGUE.get(_p2_start_kind, 4))
            if not enemy_on_ground:
                p2_jump_used = True
            if _p2_start_target:
                p2_route["connection"] = "TARGET"; p2_route["flash"] = 45
                p2_route["flash_text"] = "ターゲットコンボ！"
                p2_route["window"] = 0; p2_route["cancel_window"] = 0
                enemy_x = max(0, min(750, enemy_x + 14 * _edir))
            elif p2_combo_active and player_stun > 0:
                p2_route["connection"] = "LINK"; p2_route["flash"] = 45
                p2_route["flash_text"] = "目押しリンク！"
        if _p2_execute:
            _spec = ATTACKS[_p2_execute]
            if not enemy_on_ground and _p2_execute == "dive_kick":
                enemy_velocity_y = 10
                enemy_vx = 7 * _edir
                enemy_dive_active = True; enemy_dive_hit_done = False; enemy_dive_direction = _edir
            if "step" in _spec:
                enemy_step_window = 0
                enemy_dash_timer = 0
                enemy_x = max(0, min(750, enemy_x + _spec["step"] * _edir))
            _reach = attack_reach(enemy_char, _p2_execute, enemy_katsuragi_barehand or enemy_kbtit_barehand)
            _ax = enemy_x + 50 if _edir == 1 else enemy_x - _reach
            _atk_rect = pygame.Rect(_ax, enemy_y + _spec["y"], _reach, _spec["h"])
            if _atk_rect.colliderect(player_rect):
                if _p2_execute == "dive_kick":
                    enemy_dive_hit_done = True
                _parried = try_parry()
                _blocked = guarding and (not _spec.get("low") or crouching)
                _pierce = enemy_char == "white_tshirt" and _p2_execute in ("heavy_punch", "heavy_kick")
                _blocked_eff = _blocked and not _pierce
                _dmg = 0 if _parried or (just_guard and _blocked) else enemy_damage(_spec["chip"] if _blocked_eff else _spec["dmg"], _p2_execute)
                _black_flash = (enemy_char == "spear" and enemy_kbtit_barehand and not _blocked_eff
                                and not _parried and not (just_guard and _blocked)
                                and not frame_player_armor and not frame_player_counter
                                and gt_clone_charges == 0 and player_mirror_timer <= 0
                                and shankh_parry_timer <= 0 and not frame_player_mikiri
                                and roll_black_flash())
                if _black_flash:
                    _dmg = black_flash_damage(player_max_hp())
                    frame_black_flash_on_player = True
                # コンボ追撃（相手がのけぞり中）の通常技だけダメージ補正＋押し戻し増加
                _combo_follow = p2_combo_active and _frame_start_player_stun > 0 and not _blocked_eff and not _parried
                if _combo_follow and _dmg > 0 and not _black_flash:
                    _dmg = max(1, int(round(_dmg * combo_damage_scale(p2_combo_count, enemy_char, enemy_yaju_beast))))
                player_hp = player_hp - _dmg
                player_vx = 0 if _parried or (just_guard and _blocked) or enemy_char == "gray_hoodie" else (_spec["kb"] * 0.4 if _blocked_eff else _spec["kb"] * (0.6 if enemy_char == "beige_coat" else 1) * (combo_knockback_mult(p2_combo_count, enemy_char, enemy_yaju_beast) if _combo_follow else 1)) * _edir
                player_stun = player_stun if enemy_char == "gray_hoodie" else 0 if _parried or _blocked_eff or (enemy_char == "beige_coat" and player_char == "black_jacket") else (player_stun if enemy_char == "beige_coat" else _spec["stun"] + combo_profile(enemy_char, enemy_yaju_beast)["stun_bonus"])
                if _combo_follow and player_stun > 0:
                    player_stun = max(COMBO_HITSTUN_MIN_FRAMES, player_stun - combo_profile(enemy_char, enemy_yaju_beast)["decay"] * p2_combo_count)
                if enemy_char == "spear" and not enemy_kbtit_barehand and _p2_execute in ("heavy_punch", "heavy_kick") and not _blocked_eff and not _parried:
                    player_stun = max(player_stun, KBTIT_HEAVY_STUN)  # kbtit強攻撃でスタン
                player_hit_heavy = (not _blocked_eff) and _spec["dmg"] >= 14 and enemy_char not in ("beige_coat", "gray_hoodie")
                if _blocked_eff and enemy_char != "gray_hoodie":
                    player_guard_hit_timer = 10
                elif not _parried and "launch" in _spec and enemy_char not in ("beige_coat", "gray_hoodie"):
                    velocity_y = _spec["launch"]
                    on_ground = False
                hitstop = _spec["stop"]
                if _black_flash:
                    trigger_black_flash("enemy", player_x, player_y)
                    player_stun = max(player_stun, 60); player_hit_heavy = True
                _clean_hit = (not _parried and not _blocked_eff and not (just_guard and _blocked)
                              and not frame_player_armor and not frame_player_counter
                              and gt_clone_charges == 0 and player_mirror_timer <= 0
                              and shankh_parry_timer <= 0
                              and not (player_invuln_timer > 0 and (player_wakeup_invuln or _frame_start_player_stun == 0)))
                register_combo_hit(p2_route, enemy_char, _p2_execute, _blocked_eff, _clean_hit,
                                   p2_attack_timer, player_stun)
                print("P2の" + _spec["name"] + "! P1 HP:", player_hp)
                if player_hp <= 0:
                    player_hp = 0
                    game_over = True
                    print("P1 K.O.!")
            elif _p2_execute != "dive_kick":
                clear_combo_route(p2_route)
    # 敵MUR固有スキルAI: 近距離つかみ / 中距離剣 / 飛び道具にバリア / ゲージMAXで巨大弾
    if (enemy_char == "white_tshirt" and intro_timer == 0 and cutin_timer == 0 and not training and not two_player
            and not game_over and enemy_stun == 0 and enemy_on_ground and not enemy_crouching
            and mur_grab_state == "" and enemy_mur_grab_startup == 0 and enemy_skill_cooldown == 0):
        skill_chance = {"EASY":0.35,"NORMAL":0.55,"HARD":0.8,"ONI":1.1,"INSANE":1.6,"BEAST":2.2}[difficulty]
        dist = abs(enemy_x - player_x)
        incoming = (curry_active and (enemy_x - curry_x) * curry_direction > 0 and dist < 300) or any((enemy_x - b[0]) * b[2] > 0 and abs(enemy_x - b[0]) < 260 for b in water_balls)
        if enemy_super_gauge >= 100 and dist <= 230:
            # 巨大弾を出す距離を作るため、ステップで一度下がる
            enemy_retreat_timer = 45
            enemy_dash_timer = 18
            enemy_dash_direction = 1 if enemy_x > player_x else -1
            enemy_skill_cooldown = 30
        elif enemy_super_gauge >= 100 and dist > 230:
            enemy_super_gauge = 0
            cutin_timer = CUTIN_FRAMES
            cutin_owner = "enemy"
            enemy_curry_pose_timer = 55
            enemy_skill_cooldown = 240
            skill_text = ""
            skill_text_timer = 0
            print("P2超必殺 嘘つけ絶対見てたゾ！")
        elif incoming and enemy_mur_barrier_timer == 0 and MUR_COST <= enemy_super_gauge < 100 and random.random() < 0.10 * skill_chance:
            enemy_super_gauge = enemy_super_gauge - MUR_COST
            enemy_mur_barrier_timer = 240
            enemy_skill_cooldown = 120
            skill_text = "P2 おっそうだな"
            skill_text_timer = 60
            print("P2おっそうだな 4秒間飛び道具無効")
        elif dist <= 90 and on_ground and enemy_mur_grab_cooldown == 0 and MUR_COST <= enemy_super_gauge < 100 and random.random() < 0.020 * skill_chance:
            enemy_super_gauge = enemy_super_gauge - MUR_COST
            enemy_mur_grab_startup = 18
            enemy_mur_grab_cooldown = 210
            enemy_skill_cooldown = 100
            skill_text = "P2 つかみ！"
            skill_text_timer = 40
            print("P2 MURつかみ！")
        elif 90 < dist <= 245 and enemy_mur_sword_thrust_timer == 0 and MUR_COST <= enemy_super_gauge < 100 and random.random() < 0.010 * skill_chance:
            enemy_super_gauge = enemy_super_gauge - MUR_COST
            enemy_mur_sword_thrust_timer = 42
            enemy_mur_sword_hit_done = False
            enemy_skill_cooldown = 140
            skill_text = "P2 ぶち込んでやるぜ！"
            skill_text_timer = 60
            print("P2ぶち込んでやるぜ！")
    # 敵Shankh固有スキルAI: 近距離フラッグ / 時々カレー拳 / ゲージMAXで超必殺
    # ゲージ消費はプレイヤー側と同じ（U/I/O相当は1目盛り、超必殺は全消費）。パリイは難易度が跳ねるので入れない
    if (enemy_char == "blue_glasses" and intro_timer == 0 and cutin_timer == 0 and not training and not two_player
            and not game_over and enemy_stun == 0 and enemy_on_ground and not enemy_crouching
            and enemy_flag_timer == 0 and enemy_super_timer == 0 and enemy_skill_cooldown == 0):
        skill_chance = {"EASY":0.35,"NORMAL":0.55,"HARD":0.8,"ONI":1.1,"INSANE":1.6,"BEAST":2.2}[difficulty]
        dist = abs(enemy_x - player_x)
        if enemy_super_gauge >= 100 and random.random() < 0.035 * skill_chance:
            enemy_super_gauge = 0
            cutin_timer = CUTIN_FRAMES
            cutin_owner = "enemy"
            enemy_super_hits = 0
            enemy_curry_pose_timer = 55
            enemy_skill_cooldown = 240
            skill_text = ""
            skill_text_timer = 0
            print("P2超必殺 カレーマシンガン！")
        elif (FLAG_COST <= enemy_super_gauge < 100 and enemy_flag_cooldown == 0
                and 55 <= dist <= 175 and random.random() < 0.012 * skill_chance):
            enemy_super_gauge = enemy_super_gauge - FLAG_COST
            enemy_flag_timer = 42
            enemy_flag_hit_done = False
            enemy_flag_cooldown = 210
            enemy_skill_cooldown = 110
            skill_text = "P2 FLAG ATTACK!"
            skill_text_timer = 55
            print("P2フラッグアタック！")
        elif (CURRY_FIST_COST <= enemy_super_gauge < 100 and enemy_curry_fist_timer == 0
                and dist > 170 and random.random() < 0.006 * skill_chance):
            enemy_super_gauge = enemy_super_gauge - CURRY_FIST_COST
            enemy_curry_fist_timer = 300
            enemy_curry_pose_timer = 20
            enemy_skill_cooldown = 160
            skill_text = "P2 カレー拳強化!"
            skill_text_timer = 75
            print("P2カレー拳強化！ 5秒間攻撃力1.5倍")
    # --- 敵の通常技AI（弱/強/方向/空中も使う。難易度が高いほど強・方向技が増える） ---
    if intro_timer == 0 and cutin_timer == 0 and enemy_flag_timer == 0 and enemy_super_timer <= 95 and mur_grab_state == "" and enemy_mur_grab_startup == 0 and not enemy_komai_busy and not enemy_gt_busy and not enemy_kmr_busy and enemy_komai_counter_timer == 0 and not training and not two_player and not game_over and enemy_stun == 0:
        # 敵MURは少し遅く、敵KOMAIは一撃が重い代わり遅め（コーラ中は速い）。敵GTは糞速い
        if enemy_slow_timer > 0 and enemy_attack_kind != "curry":
            enemy_timer = enemy_timer + 0.5  # 槍投げ命中で攻撃速度低下中
        elif enemy_char == "beige_coat" and enemy_attack_kind != "curry":
            enemy_timer = enemy_timer + 1.8  # GTは速いが、攻撃間隔の調整で少しだけ間を空けた
        elif enemy_char == "black_jacket" and enemy_attack_kind != "curry":
            enemy_timer = enemy_timer + (1.20 if enemy_komai_speed_timer > 0 else 0.75)  # 敵KOMAIの攻撃頻度を少し上げた（0.60→0.75）
        elif enemy_char == "katana" and enemy_katsuragi_barehand and enemy_attack_kind != "curry":
            enemy_timer = enemy_timer + 1.20  # 葛城・素手は攻撃速度アップ
        elif enemy_char == "katana" and enemy_attack_kind != "curry":
            enemy_timer = enemy_timer + 0.80  # 葛城・刀モードは攻撃間隔が長め（斬撃が重い）
        elif enemy_char == "spear" and enemy_kbtit_barehand and enemy_attack_kind != "curry":
            enemy_timer = enemy_timer + 1.25  # kbtit素手は攻撃頻度が上がる
        elif enemy_char == "spear" and enemy_attack_kind != "curry":
            enemy_timer = enemy_timer + 0.55  # kbtitは攻撃頻度が低い
        elif enemy_char == "gym" and enemy_hideshi_rage and enemy_attack_kind != "curry":
            enemy_timer = enemy_timer + 1.25  # 怒りひでしは攻めが速い
        else:
            enemy_timer = enemy_timer + (0.88 if enemy_char == "white_tshirt" and enemy_attack_kind != "curry" else 1)
        if enemy_timer >= params[difficulty]["interval"]:
            enemy_timer = 0
            edir = -facing  # 敵が向いている方向
            kind = enemy_attack_kind
            if kind in ("air_punch", "jump_kick", "dive_kick") and enemy_on_ground:
                kind = "light_punch"  # 着地していたら地上技に化ける
            if kind in ("forward_punch", "forward_kick"):
                if enemy_step_window > 0:
                    enemy_step_window = 0
                    enemy_dash_timer = 0
                else:
                    kind = "light_punch" if kind == "forward_punch" else "light_kick"  # ステップ無しでは踏み込み技は出ない
            if kind == "curry" and enemy_char == "black_jacket":
                # KOMAIに飛び道具はない。代わりにチャージを始める
                if enemy_komai_charge_frames == 0 and enemy_komai_charge_release_timer == 0:
                    enemy_komai_charge_frames = 1
                    enemy_komai_charge_target = random.randint(45, 85)
                    skill_text = "P2 チャージ中…"
                    skill_text_timer = 40
                    print("P2 KOMAIチャージ開始")
            elif kind == "curry" and enemy_char == "white_tshirt":
                # MURはカレーバーストの代わりに便乗バースト（水玉2連撃・低火力）
                if not enemy_water_balls:
                    edir2 = -facing
                    enemy_curry_pose_timer = 24
                    enemy_water_balls.append([enemy_x + 25 + edir2 * 45, enemy_y + 15, edir2, 8])
                    enemy_water_balls.append([enemy_x + 25 + edir2 * 45, enemy_y + 15, edir2, 24])
                    print("P2の便乗バースト!")
            elif kind == "curry" and enemy_char == "katana" and enemy_katsuragi_barehand:
                pass  # 素手中は斬撃波が出せない
            elif kind == "curry" and enemy_char == "spear" and enemy_kbtit_barehand:
                pass  # kbtit素手中は槍の突き波が出せない
            elif kind == "curry" and enemy_char == "gym" and enemy_hideshi_rage:
                pass  # 怒りモードではカレーバーストが出せない
            elif kind == "curry":
                if not enemy_curry_active:
                    enemy_curry_active = True
                    enemy_curry_owner_char = enemy_char
                    enemy_curry_pose_timer = 24
                    enemy_curry_direction = edir
                    if enemy_char == "blue_glasses":
                        enemy_curry_x = enemy_x + 25 + enemy_curry_direction * 30 - 15
                        enemy_curry_y = enemy_y - 38
                    else:
                        enemy_curry_y = enemy_y - 40
                        enemy_curry_x = enemy_x - 30 if facing == 1 else enemy_x + 50
                    print("P2のカレーバースト!")
            else:
                spec = ATTACKS[kind]
                if enemy_char == "black_jacket":
                    enemy_komai_fatigue = min(100.0, enemy_komai_fatigue + KOMAI_FATIGUE.get(kind, 4))
                if "step" in spec:
                    enemy_x = max(0, min(750, enemy_x + spec["step"] * edir))
                if kind == "dive_kick":
                    enemy_velocity_y = 10
                    enemy_vx = 7 * edir
                    enemy_dive_active = True
                    enemy_dive_hit_done = False
                    enemy_dive_direction = edir
                _reach = attack_reach(enemy_char, kind, enemy_katsuragi_barehand or enemy_kbtit_barehand)
                ex = enemy_x + 50 if edir == 1 else enemy_x - _reach
                atk_rect = pygame.Rect(ex, enemy_y + spec["y"], _reach, spec["h"])
                if atk_rect.colliderect(player_rect):
                    if kind == "dive_kick":
                        enemy_dive_hit_done = True
                    parried = try_parry()
                    blocked = guarding and (not spec.get("low") or crouching)
                    # MURの強攻撃はガード貫通（ジャストガード/パリイは有効）
                    pierce = enemy_char == "white_tshirt" and kind in ("heavy_punch", "heavy_kick")
                    blocked_eff = blocked and not pierce
                    dmg = 0 if parried or (just_guard and blocked) else enemy_damage(spec["chip"] if blocked_eff else spec["dmg"], kind)
                    _black_flash = (enemy_char == "spear" and enemy_kbtit_barehand and not blocked_eff
                                    and not parried and not (just_guard and blocked)
                                    and not frame_player_armor and not frame_player_counter
                                    and gt_clone_charges == 0 and player_mirror_timer <= 0
                                    and shankh_parry_timer <= 0 and not frame_player_mikiri
                                    and roll_black_flash())
                    if _black_flash:
                        dmg = black_flash_damage(player_max_hp())
                        frame_black_flash_on_player = True
                    player_hp = player_hp - dmg
                    player_vx = 0 if parried or (just_guard and blocked) or enemy_char == "gray_hoodie" else (spec["kb"] * 0.4 if blocked_eff else spec["kb"] * (0.6 if enemy_char == "beige_coat" else 1)) * edir
                    # GTの通常技では相手が怯まない。GAKIは攻撃力0なので怯みも無い
                    # GTの攻撃では相手が怯まない。特にKOMAIはGTの攻撃で一切怯まない
                    player_stun = player_stun if enemy_char == "gray_hoodie" else 0 if parried or blocked_eff or (enemy_char == "beige_coat" and player_char == "black_jacket") else (player_stun if enemy_char == "beige_coat" else spec["stun"] + combo_profile(enemy_char, enemy_yaju_beast)["stun_bonus"])
                    if enemy_char == "spear" and not enemy_kbtit_barehand and kind in ("heavy_punch", "heavy_kick") and not blocked_eff and not parried:
                        player_stun = max(player_stun, KBTIT_HEAVY_STUN)
                    player_hit_heavy = (not blocked_eff) and spec["dmg"] >= 14 and enemy_char not in ("beige_coat", "gray_hoodie")
                    if blocked_eff and enemy_char != "gray_hoodie":
                        player_guard_hit_timer = 10
                    elif not parried and "launch" in spec and enemy_char not in ("beige_coat", "gray_hoodie"):
                        velocity_y = spec["launch"]
                        on_ground = False
                    if enemy_char == "white_tshirt" and not parried and not blocked_eff:
                        # 次の攻撃は少しだけ早くなる（以前は22F後で、はめやすかった）
                        enemy_timer = max(enemy_timer, params[difficulty]["interval"] - 32)
                    hitstop = spec["stop"]
                    if _black_flash:
                        trigger_black_flash("enemy", player_x, player_y)
                        player_stun = max(player_stun, 60); player_hit_heavy = True
                    print("P2の" + spec["name"] + "! P1 HP:", player_hp)
                    if player_hp <= 0:
                        player_hp = 0
                        game_over = True
                        print("P1 K.O.!")
            # 次の技を選ぶ（距離と状況で重み付け）
            dist = abs(enemy_x - player_x)
            hard = {"EASY":0.3,"NORMAL":0.6,"HARD":1.0,"ONI":1.4,"INSANE":1.8,"BEAST":2.2}[difficulty]
            if not enemy_on_ground:
                choices = [("air_punch",35), ("jump_kick",40), ("dive_kick",25)]
            elif not on_ground and dist < 150:
                choices = [("back_punch",45*hard+10), ("light_punch",25), ("heavy_punch",15*hard), ("light_kick",15)]
            elif dist > 200:
                choices = [("curry",45), ("heavy_kick",10*hard), ("light_kick",12), ("light_punch",10)]
            elif dist > 115:
                choices = [("curry",20), ("heavy_kick",14*hard), ("light_kick",14), ("back_kick",8*hard), ("heavy_punch",10*hard)]
            else:
                choices = [("light_punch",26), ("light_kick",22), ("heavy_punch",13*hard), ("heavy_kick",11*hard),
                           ("back_kick",10*hard), ("crouch_punch",12), ("crouch_kick",12)]
            enemy_attack_kind = random.choices([c[0] for c in choices], weights=[c[1] for c in choices])[0]
            enemy_attack = 3 if enemy_attack_kind == "curry" else (1 if enemy_attack_kind in PUNCH_KINDS or enemy_attack_kind == "crouch_punch" else 2)
            if enemy_attack_kind in ("crouch_punch", "crouch_kick"):
                enemy_crouch_timer = params[difficulty]["interval"] + 10
            print("次の攻撃", enemy_attack_kind, "敵カレー:", enemy_curry_active)
            if random.randint(1,100) <= 100 - params[difficulty]["guard"]:
                enemy_retreat_timer = 30
    # --- 敵の急降下キック持続判定（落下中ずっと、1回だけ当たる） ---
    if enemy_dive_active and not enemy_dive_hit_done and not game_over and cutin_timer == 0:
        spec = ATTACKS["dive_kick"]
        ex = enemy_x + 30 if enemy_dive_direction == 1 else enemy_x - 55
        dive_rect = pygame.Rect(ex, enemy_y + 35, 75, 55)
        if dive_rect.colliderect(pygame.Rect(player_x, player_y + (50 if crouching else 0), 50, 30 if crouching else 80)):
            enemy_dive_hit_done = True
            parried = try_parry()
            blocked = guarding
            dmg = 0 if parried or (just_guard and blocked) else enemy_damage(spec["chip"] if blocked else spec["dmg"])
            _black_flash = (enemy_char == "spear" and enemy_kbtit_barehand and not blocked
                            and not parried and not (just_guard and blocked)
                            and not frame_player_armor and not frame_player_counter
                            and gt_clone_charges == 0 and player_mirror_timer <= 0
                            and shankh_parry_timer <= 0 and not frame_player_mikiri
                            and roll_black_flash())
            if _black_flash:
                dmg = black_flash_damage(player_max_hp())
                frame_black_flash_on_player = True
            _combo_follow = two_player and p2_combo_active and _frame_start_player_stun > 0 and not blocked and not parried
            if _combo_follow and dmg > 0 and not _black_flash:
                dmg = max(1, int(round(dmg * combo_damage_scale(p2_combo_count, enemy_char, enemy_yaju_beast))))
            player_hp = player_hp - dmg
            player_vx = 0 if parried or (just_guard and blocked) or enemy_char == "gray_hoodie" else (spec["kb"] * 0.4 if blocked else spec["kb"] * (0.6 if enemy_char == "beige_coat" else 1) * (combo_knockback_mult(p2_combo_count, enemy_char, enemy_yaju_beast) if _combo_follow else 1)) * enemy_dive_direction
            player_stun = player_stun if enemy_char == "gray_hoodie" else 0 if parried or blocked or (enemy_char == "beige_coat" and player_char == "black_jacket") else (player_stun if enemy_char == "beige_coat" else spec["stun"] + combo_profile(enemy_char, enemy_yaju_beast)["stun_bonus"])
            if _combo_follow and player_stun > 0:
                player_stun = max(COMBO_HITSTUN_MIN_FRAMES, player_stun - combo_profile(enemy_char, enemy_yaju_beast)["decay"] * p2_combo_count)
            player_hit_heavy = (not blocked) and enemy_char not in ("beige_coat", "gray_hoodie")
            if blocked and enemy_char != "gray_hoodie":
                player_guard_hit_timer = 10
            hitstop = spec["stop"]
            if two_player:
                _clean_hit = (not parried and not blocked and not (just_guard and blocked)
                              and not frame_player_armor and not frame_player_counter
                              and gt_clone_charges == 0 and player_mirror_timer <= 0
                              and shankh_parry_timer <= 0
                              and not (player_invuln_timer > 0 and (player_wakeup_invuln or _frame_start_player_stun == 0)))
                register_combo_hit(p2_route, enemy_char, "dive_kick", blocked, _clean_hit,
                                   p2_attack_timer, player_stun)
            if _black_flash:
                trigger_black_flash("enemy", player_x, player_y)
                player_stun = max(player_stun, 60); player_hit_heavy = True
            print("P2の急降下キック! P1 HP:", player_hp)
            if player_hp <= 0:
                player_hp = 0
                game_over = True
                print("P1 K.O.!")
    if enemy_dive_active and enemy_on_ground:
        enemy_dive_active = False
    # --- プレイヤー通常技（弱/強/方向/空中）SF方式 ---
    # 発生フレームの後に判定が出る。硬直中に押した技は入力バッファに入り硬直明けに出る（目押し）。
    # ターゲットコンボの次の技だけ、受付中に押すと硬直を中断して出る。
    pressed_kind = None
    if mur_pending_attack_timer > 0 and cutin_timer == 0:
        if (player_stun > 0 and not frame_player_armor) or game_over or mur_grab_state != "":
            mur_pending_attack_kind = ""
            mur_pending_attack_timer = 0
        else:
            mur_pending_attack_timer = mur_pending_attack_timer - 1
            if mur_pending_attack_timer == 0 and mur_pending_attack_kind:
                pressed_kind = mur_pending_attack_kind
                mur_pending_attack_kind = ""
    _p1_start_kind = None
    _p1_start_target = False
    if intro_timer == 0 and cutin_timer == 0 and not game_over and player_stun == 0 and not guarding and not komai_busy and not gt_busy and not kmr_busy:
        shift = p1_heavy_held
        fwd_key = keys[pygame.K_d] if facing == 1 else keys[pygame.K_a]
        back_key = keys[pygame.K_a] if facing == 1 else keys[pygame.K_d]
        _input_kind = None
        if p1_punch_held and not punch_pressed and (on_ground or not jump_kick_used):
            punch_pressed = True
            if not on_ground:
                _input_kind = "air_punch"
            elif crouching:
                _input_kind = "crouch_punch"
            elif shift:
                _input_kind = "heavy_punch"
            elif fwd_key and ((player_step_window > 0 and dash_direction == facing)
                              or "forward_punch" in target_next_options(player_char, p1_route["history"])):
                _input_kind = "forward_punch"
            elif back_key:
                _input_kind = "back_punch"
            else:
                _input_kind = "light_punch"
        elif p1_kick_held and not kick_pressed and (on_ground or not jump_kick_used):
            kick_pressed = True
            if not on_ground:
                _input_kind = "dive_kick" if keys[pygame.K_x] else "jump_kick"
            elif crouching:
                _input_kind = "crouch_kick"
            elif shift:
                _input_kind = "heavy_kick"
            elif fwd_key and ((player_step_window > 0 and dash_direction == facing)
                              or "forward_kick" in target_next_options(player_char, p1_route["history"])):
                _input_kind = "forward_kick"
            elif back_key:
                _input_kind = "back_kick"
            else:
                _input_kind = "light_kick"
        if _input_kind is not None:
            if (mur_pending_attack_timer == 0 and attack_timer > 0 and p1_route["window"] > 0
                    and _input_kind in target_next_options(player_char, p1_route["history"])):
                _p1_start_kind = _input_kind; _p1_start_target = True
            elif attack_timer == 0 and mur_pending_attack_timer == 0:
                _p1_start_kind = _input_kind
            elif player_attack_kind in ATTACKS or attack_timer == 0:
                p1_buffered_kind = _input_kind; p1_buffer_timer = COMBO_INPUT_BUFFER_FRAMES
        if _p1_start_kind is None and p1_buffered_kind and mur_pending_attack_timer == 0:
            if (attack_timer > 0 and p1_route["window"] > 0
                    and p1_buffered_kind in target_next_options(player_char, p1_route["history"])):
                _p1_start_kind = p1_buffered_kind; _p1_start_target = True
                p1_buffered_kind = ""; p1_buffer_timer = 0
            elif attack_timer == 0:
                _p1_start_kind = p1_buffered_kind
                p1_buffered_kind = ""; p1_buffer_timer = 0
    if _p1_start_kind is not None:
        _spec_start = ATTACKS[_p1_start_kind]
        _startup = normal_startup(player_char, _p1_start_kind, yaju_beast,
                                  target=_p1_start_target, speed_up=komai_speed_timer > 0,
                                  barehand=(katsuragi_barehand or kbtit_barehand), slow=player_slow_timer > 0)
        mur_pending_attack_kind = _p1_start_kind
        mur_pending_attack_timer = _startup
        attack_timer = _startup + normal_recovery(player_char, _p1_start_kind,
                                                  speed_up=komai_speed_timer > 0,
                                                  barehand=(katsuragi_barehand or kbtit_barehand), slow=player_slow_timer > 0)
        player_attack_total = attack_timer
        player_attack_kind = _p1_start_kind
        if player_char == "black_jacket":
            komai_fatigue = min(100.0, komai_fatigue + KOMAI_FATIGUE.get(_p1_start_kind, 4))
        if not on_ground:
            jump_kick_used = True
        if _p1_start_target:
            p1_route["connection"] = "TARGET"; p1_route["flash"] = 45
            p1_route["flash_text"] = "ターゲットコンボ！"
            p1_route["window"] = 0; p1_route["cancel_window"] = 0
            player_x = max(0, min(750, player_x + 14 * facing))  # 離れないよう少し踏み込む
        elif combo_active and enemy_stun > 0:
            p1_route["connection"] = "LINK"; p1_route["flash"] = 45
            p1_route["flash_text"] = "目押しリンク！"
        if training and _p1_start_kind not in ("light_punch", "light_kick", "crouch_punch", "crouch_kick"):
            skill_text = _spec_start["name"] + "!"
            skill_text_timer = 28
    if pressed_kind is not None:
        spec = ATTACKS[pressed_kind]
        if not on_ground:
            jump_kick_used = True
            if pressed_kind == "dive_kick":
                velocity_y = 10
                player_vx = 7 * facing
                dive_kick_active = True
                dive_kick_hit_done = False
                dive_direction = facing
        if "step" in spec:
            player_step_window = 0
            dash_timer = 0
            player_x = max(0, min(750, player_x + spec["step"] * facing))
        if training and pressed_kind not in ("light_punch", "light_kick", "crouch_punch", "crouch_kick"):
            # 技名表示はトレーニングモードだけ
            skill_text = spec["name"] + "!"
            skill_text_timer = 28
        _reach = attack_reach(player_char, pressed_kind, katsuragi_barehand or kbtit_barehand)
        ax = player_x + 50 if facing == 1 else player_x - _reach
        atk_rect = pygame.Rect(ax, player_y + spec["y"], _reach, spec["h"])
        if atk_rect.colliderect(enemy_rect):
            if pressed_kind == "dive_kick":
                dive_kick_hit_done = True
            # MURの強攻撃はガード貫通
            enemy_guarded = (two_player and p2_guarding and (not spec.get("low") or p2_crouching) and not (player_char == "white_tshirt" and pressed_kind in ("heavy_punch", "heavy_kick"))) or ((not training) and enemy_sleep_timer == 0 and not (player_char == "white_tshirt" and pressed_kind in ("heavy_punch", "heavy_kick")) and random.randint(1,100) <= params[difficulty]["guard"] and (not spec.get("low") or enemy_crouching) and (enemy_timer < params[difficulty]["interval"] - 10 or difficulty in ("INSANE","BEAST")))
            _dmg = player_damage(spec["chip"] if enemy_guarded else spec["dmg"], pressed_kind)
            _black_flash = (player_char == "spear" and kbtit_barehand and not enemy_guarded
                            and not frame_enemy_armor and not frame_enemy_counter
                            and enemy_gt_clone_charges == 0 and enemy_mirror_timer <= 0
                            and enemy_parry_timer <= 0 and not frame_enemy_mikiri
                            and roll_black_flash())
            if _black_flash:
                _dmg = black_flash_damage(enemy_max_hp())
                frame_black_flash_on_enemy = True
            # コンボ追撃（相手がのけぞり中）の通常技だけダメージ補正＋押し戻し増加
            _combo_follow = combo_active and _frame_start_enemy_stun > 0 and not enemy_guarded
            if _combo_follow and _dmg > 0 and not _black_flash:
                _dmg = max(1, int(round(_dmg * combo_damage_scale(combo_count, player_char, yaju_beast))))
            enemy_hp = enemy_hp - _dmg
            enemy_vx = 0 if player_char == "gray_hoodie" else (spec["kb"] * 0.4 if enemy_guarded else spec["kb"] * (0.6 if player_char == "beige_coat" else 1) * (combo_knockback_mult(combo_count, player_char, yaju_beast) if _combo_follow else 1)) * facing
            # GTの通常技では相手が怯まない。GAKIは攻撃力0なので怯みも無い
            # GTの攻撃では相手が怯まない。特にKOMAIはGTの攻撃で一切怯まない
            enemy_stun = enemy_stun if player_char == "gray_hoodie" else 0 if enemy_guarded or (player_char == "beige_coat" and enemy_char == "black_jacket") else (enemy_stun if player_char == "beige_coat" else spec["stun"] + combo_profile(player_char, yaju_beast)["stun_bonus"])
            if _combo_follow and enemy_stun > 0:
                enemy_stun = max(COMBO_HITSTUN_MIN_FRAMES, enemy_stun - combo_profile(player_char, yaju_beast)["decay"] * combo_count)
            if player_char == "spear" and not kbtit_barehand and pressed_kind in ("heavy_punch", "heavy_kick") and not enemy_guarded:
                enemy_stun = max(enemy_stun, KBTIT_HEAVY_STUN)  # kbtit強攻撃でスタン
            enemy_hit_heavy = (not enemy_guarded) and spec["dmg"] >= 14 and player_char not in ("beige_coat", "gray_hoodie")
            if enemy_guarded and player_char != "gray_hoodie":
                enemy_guard_timer = 12
            elif "launch" in spec and player_char not in ("beige_coat", "gray_hoodie"):
                enemy_velocity_y = spec["launch"]
                enemy_on_ground = False
            hitstop = spec["stop"]
            if _black_flash:
                trigger_black_flash("player", enemy_x, enemy_y)
                enemy_stun = max(enemy_stun, 60); enemy_hit_heavy = True
            if enemy_guarded and not two_player and difficulty in ("INSANE","BEAST"):
                enemy_attack_kind = "light_punch" if pressed_kind in PUNCH_KINDS else "light_kick"
                enemy_attack = 1 if pressed_kind in PUNCH_KINDS else 2
                enemy_timer = params[difficulty]["interval"] - 1
                enemy_stun = 0
            # SF方式: 硬直は短くならない。代わりにターゲット受付と必殺キャンセル受付を開く。
            # アーマー/カウンター/影分身/捌き/パリイ/無敵で無効化される当たりでは開かない。
            _clean_hit = (not enemy_guarded and not frame_enemy_armor and not frame_enemy_counter
                          and enemy_gt_clone_charges == 0 and enemy_mirror_timer <= 0
                          and enemy_parry_timer <= 0
                          and not (enemy_invuln_timer > 0 and (enemy_wakeup_invuln or _frame_start_enemy_stun == 0)))
            register_combo_hit(p1_route, player_char, pressed_kind, enemy_guarded, _clean_hit,
                               attack_timer, enemy_stun)
            print(spec["name"] + "！ P2 HP:", enemy_hp)
            if enemy_hp <= 0:
                enemy_hp = 0
                game_over = True
                print("K.O.!")
        elif pressed_kind != "dive_kick":
            clear_combo_route(p1_route)  # 空振りではターゲットもキャンセルも開かない
    # --- 急降下キック持続判定（落下中ずっと足元に判定、1回だけ当たる） ---
    if dive_kick_active and not dive_kick_hit_done and not game_over and cutin_timer == 0:
        spec = ATTACKS["dive_kick"]
        ax = player_x + 30 if dive_direction == 1 else player_x - 55
        dive_rect = pygame.Rect(ax, player_y + 35, 75, 55)
        if dive_rect.colliderect(pygame.Rect(enemy_x, enemy_y + (50 if enemy_crouching else 0), 50, 30 if enemy_crouching else 80)):
            dive_kick_hit_done = True
            enemy_guarded = (two_player and p2_guarding) or ((not training) and enemy_sleep_timer == 0 and random.randint(1,100) <= params[difficulty]["guard"] and (enemy_timer < params[difficulty]["interval"] - 10 or difficulty in ("INSANE","BEAST")))
            _dmg = player_damage(spec["chip"] if enemy_guarded else spec["dmg"], "dive_kick")
            _black_flash = (player_char == "spear" and kbtit_barehand and not enemy_guarded
                            and not frame_enemy_armor and not frame_enemy_counter
                            and enemy_gt_clone_charges == 0 and enemy_mirror_timer <= 0
                            and enemy_parry_timer <= 0 and not frame_enemy_mikiri
                            and roll_black_flash())
            if _black_flash:
                _dmg = black_flash_damage(enemy_max_hp())
                frame_black_flash_on_enemy = True
            _combo_follow = combo_active and _frame_start_enemy_stun > 0 and not enemy_guarded
            if _combo_follow and _dmg > 0 and not _black_flash:
                _dmg = max(1, int(round(_dmg * combo_damage_scale(combo_count, player_char, yaju_beast))))
            enemy_hp = enemy_hp - _dmg
            enemy_vx = 0 if player_char == "gray_hoodie" else (spec["kb"] * 0.4 if enemy_guarded else spec["kb"] * (0.6 if player_char == "beige_coat" else 1) * (combo_knockback_mult(combo_count, player_char, yaju_beast) if _combo_follow else 1)) * dive_direction
            enemy_stun = enemy_stun if player_char == "gray_hoodie" else 0 if enemy_guarded or (player_char == "beige_coat" and enemy_char == "black_jacket") else (enemy_stun if player_char == "beige_coat" else spec["stun"] + combo_profile(player_char, yaju_beast)["stun_bonus"])
            if _combo_follow and enemy_stun > 0:
                enemy_stun = max(COMBO_HITSTUN_MIN_FRAMES, enemy_stun - combo_profile(player_char, yaju_beast)["decay"] * combo_count)
            enemy_hit_heavy = (not enemy_guarded) and player_char not in ("beige_coat", "gray_hoodie")
            if enemy_guarded and player_char != "gray_hoodie":
                enemy_guard_timer = 12
                if difficulty in ("INSANE","BEAST"):
                    enemy_attack_kind = "light_kick"
                    enemy_attack = 2
                    enemy_timer = params[difficulty]["interval"] - 1
                    enemy_stun = 0
            hitstop = spec["stop"]
            _clean_hit = (not enemy_guarded and not frame_enemy_armor and not frame_enemy_counter
                          and enemy_gt_clone_charges == 0 and enemy_mirror_timer <= 0
                          and enemy_parry_timer <= 0
                          and not (enemy_invuln_timer > 0 and (enemy_wakeup_invuln or _frame_start_enemy_stun == 0)))
            register_combo_hit(p1_route, player_char, "dive_kick", enemy_guarded, _clean_hit,
                               attack_timer, enemy_stun)
            if _black_flash:
                trigger_black_flash("player", enemy_x, enemy_y)
                enemy_stun = max(enemy_stun, 60); enemy_hit_heavy = True
            print("急降下キック！ P2 HP:", enemy_hp)
            if enemy_hp <= 0:
                enemy_hp = 0
                game_over = True
                print("K.O.!")
    if dive_kick_active and on_ground:
        dive_kick_active = False
    if not p1_punch_held:
        punch_pressed = False
    if not p1_kick_held:
        kick_pressed = False
    _p1_proj_cancel = (p1_route["cancel_window"] > 0 and attack_timer > 0
                       and player_attack_kind in ATTACKS)
    if intro_timer == 0 and cutin_timer == 0 and p1_projectile_held and player_char != "black_jacket" and not (player_char == "gym" and hideshi_rage) and not (player_char == "katana" and katsuragi_barehand) and not (player_char == "spear" and kbtit_barehand) and not curry_pressed and not curry_active and not water_balls and curry_cooldown == 0 and mur_grab_state == "" and not game_over and player_stun == 0 and (attack_timer == 0 or _p1_proj_cancel) and not guarding and not crouching and not gt_busy and not kmr_busy:
        if _p1_proj_cancel:
            consume_combo_cancel(p1_route)
            attack_timer = 0  # 飛び道具キャンセルで通常技の硬直を中断
        curry_pressed = True
        curry_pose_timer = 24
        if player_char == "white_tshirt":
            # 便乗バースト: 低火力の水玉2連撃（カレーバーストの代わり、ゲージ消費なし）
            curry_cooldown = 62
            water_balls.append([player_x + 25 + facing * 45, player_y + 15, facing, 8])
            water_balls.append([player_x + 25 + facing * 45, player_y + 15, facing, 24])
            if training:
                skill_text = "便乗バースト！"
                skill_text_timer = 35
            print("便乗バースト！")
        else:
            curry_cooldown = 90 if player_char == "spear" else 78 if player_char == "katana" else 60
            curry_active = True
            curry_owner_char = player_char
            curry_direction = facing
            if player_char == "blue_glasses":
                # Shankhは口からカレーバースト
                curry_x = player_x + 25 + facing * 30 - 15
                curry_y = player_y - 38
            else:
                curry_x = player_x + 50 if facing == 1 else player_x - 30
                curry_y = player_y - 40
            print("斬撃波！" if player_char == "katana" else "カレーバースト！")
    if curry_cooldown > 0:
        curry_cooldown = curry_cooldown - 1
    if not p1_projectile_held:
        curry_pressed = False

    if curry_active and cutin_timer == 0:
        curry_x = curry_x + 8*curry_direction
    if enemy_curry_active:
        if cutin_timer == 0:
            enemy_curry_x = enemy_curry_x + 8 * enemy_curry_direction
        enemy_curry_rect = pygame.Rect(enemy_curry_x,enemy_curry_y,30,44)
        if (cutin_timer == 0 and enemy_curry_active and player_char == "katana"
                and not katsuragi_barehand and guarding and not crouching
                and enemy_curry_rect.colliderect(player_rect)):
            # 葛城: 立ちガードで飛び道具を刀で跳ね返す（素手中・しゃがみでは不可）
            enemy_curry_active = False
            curry_active = True; curry_owner_char = "katana"
            curry_x = enemy_curry_x; curry_y = enemy_curry_y
            curry_direction = -enemy_curry_direction
            player_guard_hit_timer = 10
            spawn_clash_effect(player_x + 25 + facing * 30, player_y + 20)
            skill_text = "跳ね返し！"; skill_text_timer = 45
            print("葛城 ガードで飛び道具を跳ね返した！")
        if cutin_timer == 0 and (mur_barrier_timer > 0 or komai_projectile_null_active()) and enemy_curry_rect.colliderect(player_rect.inflate(50, 50)):
            enemy_curry_active = False
            spawn_clash_effect(enemy_curry_x + 15, enemy_curry_y + 15)
            print("おっそうだな カレーバースト無効！")
        if cutin_timer == 0 and enemy_curry_active and enemy_curry_rect.colliderect(player_rect):
            enemy_curry_active = False
            parried = try_parry()
            blocked = guarding
            player_hp = player_hp - (0 if parried or (just_guard and blocked) else (2 if blocked else 10) if enemy_curry_owner_char == "spear" else enemy_damage(4 if blocked else 20))
            player_vx = (0 if parried or (just_guard and blocked) or enemy_char == "gray_hoodie" else (2.5 * enemy_curry_direction if blocked else 8 * enemy_curry_direction))
            player_stun = player_stun if enemy_char == "gray_hoodie" else (0 if parried or blocked or (enemy_char == "beige_coat" and player_char == "black_jacket") else (player_stun if enemy_char == "beige_coat" else 20))
            player_hit_heavy = (not blocked) and enemy_char not in ("beige_coat", "gray_hoodie")
            if blocked and enemy_char != "gray_hoodie":
                player_guard_hit_timer = 10
            hitstop = 5
            print("P2のカレーバースト命中! P1 HP:",player_hp)
            if player_hp <= 0:
                player_hp = 0
                game_over = True
                print("P1 K.O.!")
            elif enemy_curry_x > 800 or enemy_curry_x < - 30:
                enemy_curry_active = False
    # --- 便乗バースト（水玉2連撃・各6ダメージ） ---
    if cutin_timer == 0:
        for ball in water_balls[:]:
            if ball[3] > 0:
                ball[3] = ball[3] - 1
                continue
            ball[0] = ball[0] + 9 * ball[2]
            ball_rect = pygame.Rect(ball[0] - 14, ball[1] - 14, 28, 28)
            if (enemy_mur_barrier_timer > 0 or komai_projectile_null_active(enemy=True)) and ball_rect.colliderect(enemy_rect.inflate(50, 50)):
                water_balls.remove(ball)
                spawn_clash_effect(ball[0], ball[1])
                print("P2おっそうだな 水玉無効！")
                continue
            if enemy_curry_active and ball_rect.colliderect(pygame.Rect(enemy_curry_x, enemy_curry_y, 30, 44)):
                water_balls.remove(ball)
                enemy_curry_active = False
                spawn_clash_effect(ball[0], ball[1])
                print("水玉とカレー相殺！")
                if enemy_char == "gray_hoodie":
                    gaki_register_success("enemy", "カレー相殺で捌き成功")
                continue
            clashed = False
            for eball in enemy_water_balls[:]:
                if eball[3] == 0 and ball_rect.colliderect(pygame.Rect(eball[0] - 14, eball[1] - 14, 28, 28)):
                    water_balls.remove(ball)
                    enemy_water_balls.remove(eball)
                    spawn_clash_effect(ball[0], ball[1])
                    print("水玉相殺！")
                    clashed = True
                    break
            if clashed:
                continue
            if not game_over and ball_rect.colliderect(enemy_rect):
                water_balls.remove(ball)
                enemy_guarded = (two_player and p2_guarding) or ((not training) and random.randint(1,100) <= params[difficulty]["guard"] and (enemy_timer < params[difficulty]["interval"] - 10 or difficulty in ("INSANE","BEAST")))
                if enemy_char == "katana" and not enemy_katsuragi_barehand and enemy_guarded and not enemy_crouching:
                    enemy_water_balls.append([ball[0], ball[1], -ball[2], 0])
                    enemy_guard_timer = 10
                    spawn_clash_effect(ball[0], ball[1])
                    skill_text = "P2 跳ね返し！"; skill_text_timer = 45
                    print("P2葛城 水玉を跳ね返した！")
                    continue
                enemy_hp = max(0, enemy_hp - (2 if enemy_guarded else 6))
                enemy_vx = (1.5 if enemy_guarded else 4) * ball[2]
                enemy_stun = 0 if enemy_guarded else 16
                enemy_hit_heavy = False
                if enemy_guarded:
                    enemy_guard_timer = 10
                hitstop = 3
                print("便乗バースト命中！ P2 HP:", enemy_hp)
                if enemy_hp <= 0:
                    game_over = True
                    print("K.O.!")
                continue
            if ball[0] < -40 or ball[0] > 840:
                water_balls.remove(ball)
        for ball in enemy_water_balls[:]:
            if ball[3] > 0:
                ball[3] = ball[3] - 1
                continue
            ball[0] = ball[0] + 9 * ball[2]
            ball_rect = pygame.Rect(ball[0] - 14, ball[1] - 14, 28, 28)
            if (mur_barrier_timer > 0 or komai_projectile_null_active()) and ball_rect.colliderect(player_rect.inflate(50, 50)):
                enemy_water_balls.remove(ball)
                spawn_clash_effect(ball[0], ball[1])
                print("おっそうだな 水玉無効！")
                continue
            if curry_active and ball_rect.colliderect(pygame.Rect(curry_x, curry_y, 30, 44)):
                enemy_water_balls.remove(ball)
                curry_active = False
                spawn_clash_effect(ball[0], ball[1])
                print("水玉とカレー相殺！")
                if player_char == "gray_hoodie":
                    gaki_register_success("player", "カレー相殺で捌き成功")
                continue
            if not game_over and ball_rect.colliderect(player_rect):
                enemy_water_balls.remove(ball)
                if player_char == "katana" and not katsuragi_barehand and guarding and not crouching:
                    water_balls.append([ball[0], ball[1], -ball[2], 0])
                    player_guard_hit_timer = 10
                    spawn_clash_effect(ball[0], ball[1])
                    skill_text = "跳ね返し！"; skill_text_timer = 45
                    print("葛城 水玉を跳ね返した！")
                    continue
                parried = try_parry()
                blocked = guarding
                dmg = 0 if parried or (just_guard and blocked) else (2 if blocked else 6)
                player_hp = max(0, player_hp - dmg)
                player_vx = 0 if parried else (1.5 if blocked else 4) * ball[2]
                player_stun = 0 if parried or blocked else 16
                player_hit_heavy = False
                if blocked and not parried:
                    player_guard_hit_timer = 10
                hitstop = 3
                print("P2便乗バースト命中! P1 HP:", player_hp)
                if player_hp <= 0:
                    game_over = True
                    print("P1 K.O.!")
                continue
            if ball[0] < -40 or ball[0] > 840:
                enemy_water_balls.remove(ball)
    curry_rect = pygame.Rect(curry_x,curry_y,30,44)
    enemy_guarded = (two_player and p2_guarding) or ((not training) and enemy_sleep_timer == 0 and random.randint(1,100) <= params[difficulty]["guard"] and (enemy_timer < params[difficulty]["interval"] - 10 or difficulty in ("INSANE","BEAST")))
    if curry_active and enemy_curry_active and cutin_timer == 0 and curry_rect.colliderect(enemy_curry_rect):
        spawn_clash_effect((curry_x + enemy_curry_x) / 2 + 15, (curry_y + enemy_curry_y) / 2 + 15)
        shake = max(shake, 4)
        curry_active = False
        enemy_curry_active = False
        print("カレー相殺！")
        if player_char == "gray_hoodie":
            gaki_register_success("player", "カレー相殺で捌き成功")
        if enemy_char == "gray_hoodie":
            gaki_register_success("enemy", "カレー相殺で捌き成功")
    if (curry_active and cutin_timer == 0 and enemy_char == "katana"
            and not enemy_katsuragi_barehand and enemy_guarded and not enemy_crouching
            and curry_rect.colliderect(enemy_rect)):
        curry_active = False
        enemy_curry_active = True; enemy_curry_owner_char = "katana"
        enemy_curry_x = curry_x; enemy_curry_y = curry_y
        enemy_curry_direction = -curry_direction
        enemy_guard_timer = 10
        spawn_clash_effect(enemy_x + 25 - facing * 30, enemy_y + 20)
        skill_text = "P2 跳ね返し！"; skill_text_timer = 45
        print("P2葛城 ガードで飛び道具を跳ね返した！")
    if curry_active and cutin_timer == 0 and (enemy_mur_barrier_timer > 0 or komai_projectile_null_active(enemy=True)) and curry_rect.colliderect(enemy_rect.inflate(50, 50)):
        curry_active = False
        spawn_clash_effect(curry_x + 15, curry_y + 15)
        print("P2おっそうだな カレーバースト無効！")
    if curry_active and cutin_timer == 0 and curry_rect.colliderect(enemy_rect):
        enemy_hp = enemy_hp - ((2 if enemy_guarded else 10) if curry_owner_char == "spear" else player_damage(4 if enemy_guarded else 20))
        enemy_vx = 0 if player_char == "gray_hoodie" else (2.5 * curry_direction if enemy_guarded else 8 * curry_direction)
        enemy_stun = enemy_stun if player_char == "gray_hoodie" else (0 if enemy_guarded or (player_char == "beige_coat" and enemy_char == "black_jacket") else (enemy_stun if player_char == "beige_coat" else 20))
        enemy_hit_heavy = player_char not in ("beige_coat", "gray_hoodie")
        if enemy_guarded and player_char != "gray_hoodie":
            enemy_guard_timer = 12
            enemy_stun = 0
        hitstop = 5
        if enemy_guarded and not two_player and difficulty in ("INSANE","BEAST"):
            enemy_attack = 3
            enemy_attack_kind = "curry"
            enemy_timer = params[difficulty]["interval"] - 1
            enemy_stun = 0
        print("カレーバースト命中！ P2 HP:",enemy_hp)
        curry_active = False
        if enemy_hp <= 0:
            enemy_hp = 0
            game_over = True
            print("K.O.!")
    elif cutin_timer == 0 and (curry_x > 800 or curry_x < -30):
        curry_active = False

    # --- 無敵時間: 被弾直後/起き上がりの無敵中はダメージを無効化する ---
    # カウンター構え・影分身・パリイ・捌きが成立する時はそちらを優先する（ご褒美を消さない）。
    # 多段技は被弾直後無敵では止めない（起き上がり無敵では止める。GAKI確定勝利だけは止めない）。
    # コンボ: 相手がまだのけぞり中（フレーム開始時にstun>0）の追撃は真コンボとして
    # 被弾直後無敵を通す。のけぞりが終わった後の再ヒットは従来どおり無敵で止める（はめ防止）。
    # 起き上がり無敵はのけぞり中でも止める。P1へのダメージは人間P2（2P VS/オンライン）の
    # 追撃だけ通し、CPUの攻撃間隔・鬼畜さは従来どおりにする。
    _player_multi_hit = (enemy_super_timer > 0 or bool(enemy_curry_rain) or enemy_komai_fire_timer > 0
                         or enemy_kmr_barrage_timer > 0 or mur_grab_state == "enemy")
    _enemy_multi_hit = (super_timer > 0 or bool(curry_rain) or komai_fire_timer > 0
                        or kmr_barrage_timer > 0 or mur_grab_state == "player")
    _gaki_guaranteed = gaki_super_timer > 0
    if player_hp < prev_player_hp and prev_player_hp > 0 and not training:
        if player_char == "gym":
            # ひでし耐久: 怒り前は被ダメージ0.65倍、怒り後は1.35倍。
            # ただしKOMAI・YAJUからのダメージは通常ダメージ（等倍。怒り後も1.35倍にならない）
            _raw = prev_player_hp - player_hp
            _mult = 1.0 if frame_black_flash_on_player or enemy_char in ("black_jacket", "blue_suit") else (1.35 if hideshi_rage else 0.65)
            player_hp = max(0, prev_player_hp - max(1, int(round(_raw * _mult))))
            if player_hp > 0:
                game_over = False
        _dealt = prev_player_hp - player_hp
        _guarded_chip = guarding or player_guard_hit_timer > 0
        _true_combo = two_player and _frame_start_player_stun > 0 and not player_wakeup_invuln
        if (player_invuln_timer > 0 and not frame_player_counter and gt_clone_charges == 0
                and shankh_parry_timer <= 0 and player_mirror_timer <= 0
                and not _gaki_guaranteed and not _true_combo
                and (player_wakeup_invuln or not _player_multi_hit)):
            player_hp = prev_player_hp
            game_over = False
            player_stun = max(0, _frame_start_player_stun - 1)
            player_hit_heavy = _frame_start_player_hit_heavy
            if player_wakeup_invuln:
                player_vx = 0
            spawn_clash_effect(player_x + 25, player_y + 35)
            print("無敵時間でダメージ無効！ P1 HP:", player_hp)
        elif not _guarded_chip and not game_over:
            # 被弾直後の短い無敵。重い一撃ほど少し長く、GTの高速連打は短めにして個性を残す
            _invuln = 4 if enemy_char == "beige_coat" else 14 if _dealt >= 24 else 12 if _dealt >= 14 else POST_HIT_INVULN_FRAMES
            if _invuln > player_invuln_timer:
                player_invuln_timer = _invuln
                player_wakeup_invuln = False
    if enemy_hp < prev_enemy_hp and prev_enemy_hp > 0 and not training:
        if enemy_char == "gym":
            # KOMAI・YAJUからのダメージは通常ダメージ（等倍）
            _raw = prev_enemy_hp - enemy_hp
            _mult = 1.0 if frame_black_flash_on_enemy or player_char in ("black_jacket", "blue_suit") else (1.35 if enemy_hideshi_rage else 0.65)
            enemy_hp = max(0, prev_enemy_hp - max(1, int(round(_raw * _mult))))
            if enemy_hp > 0:
                game_over = False
        _dealt = prev_enemy_hp - enemy_hp
        _guarded_chip = p2_guarding or enemy_guard_timer > 0
        _true_combo = _frame_start_enemy_stun > 0 and not enemy_wakeup_invuln
        if (enemy_invuln_timer > 0 and not frame_enemy_counter and enemy_gt_clone_charges == 0
                and enemy_parry_timer <= 0 and enemy_mirror_timer <= 0
                and not _gaki_guaranteed and not _true_combo
                and (enemy_wakeup_invuln or not _enemy_multi_hit)):
            enemy_hp = prev_enemy_hp
            game_over = False
            enemy_stun = max(0, _frame_start_enemy_stun - 1)
            enemy_hit_heavy = _frame_start_enemy_hit_heavy
            if enemy_wakeup_invuln:
                enemy_vx = 0
            spawn_clash_effect(enemy_x + 25, enemy_y + 35)
            print("無敵時間でダメージ無効！ P2 HP:", enemy_hp)
        elif not _guarded_chip and not game_over:
            _invuln = 4 if player_char == "beige_coat" else 14 if _dealt >= 24 else 12 if _dealt >= 14 else POST_HIT_INVULN_FRAMES
            if _invuln > enemy_invuln_timer:
                enemy_invuln_timer = _invuln
                enemy_wakeup_invuln = False
    # P2 Shankhパリイ / P2ジャストガード: このフレームの被弾を無効化する
    if two_player and enemy_parry_timer > 0 and enemy_hp < prev_enemy_hp and prev_enemy_hp > 0 and mur_grab_state == "":
        enemy_hp = prev_enemy_hp
        game_over = False
        enemy_parry_timer = 0
        enemy_stun = 0
        enemy_hit_heavy = False
        enemy_guard_timer = 0
        if not (player_char == "black_jacket" and komai_armor_timer > 0):
            # アーマー付与中のKOMAIはパリイでもひるまない（ダメージ無効だけ成立）
            player_stun = max(player_stun, 55)
            player_vx = -5 * facing
        enemy_super_gauge = min(100, enemy_super_gauge + 25 * GAUGE_GAIN_MULT["blue_glasses"])  # Shankhはゲージ増加0.9倍
        hitstop = max(hitstop, 6)
        skill_text = "P2 PARRY!"
        skill_text_timer = 60
        spawn_clash_effect(enemy_x + 25, enemy_y + 35)
        print("P2パリイ成功！")
    elif two_player and p2_just_guard and enemy_hp < prev_enemy_hp and prev_enemy_hp > 0 and enemy_guard_timer > 0:
        enemy_hp = prev_enemy_hp
        game_over = False
        enemy_stun = 0
        enemy_hit_heavy = False
        enemy_vx = 0
        enemy_guard_timer = 0
        print("P2ジャストガード！ ダメージ0")
    # 葛城・見切り: 構え中に被弾したら無効化して相手を1秒スタンさせる
    if frame_player_mikiri and player_hp < prev_player_hp and prev_player_hp > 0:
        player_hp = prev_player_hp
        game_over = False
        player_stun = 0; player_hit_heavy = False; player_vx = 0
        katsuragi_mikiri_timer = 0
        if enemy_char == "black_jacket" and enemy_komai_armor_timer > 0:
            skill_text = "見切り！ しかしアーマーで怯まない"; skill_text_timer = 60
        else:
            enemy_stun = max(enemy_stun, KATSURAGI_MIKIRI_STUN)
            enemy_vx = 0; enemy_timer = 0; enemy_komai_charge_frames = 0
            if two_player:
                p2_attack_timer = 0; p2_pending_kind = ""; p2_pending_timer = 0
            skill_text = "見切り！ 相手が1秒スタン"; skill_text_timer = 65
        hitstop = max(hitstop, 5)
        spawn_clash_effect(player_x + 25, player_y + 35)
        print("見切り成功！ ダメージ無効＋相手1秒スタン")
    if frame_enemy_mikiri and enemy_hp < prev_enemy_hp and prev_enemy_hp > 0:
        enemy_hp = prev_enemy_hp
        game_over = False
        enemy_stun = 0; enemy_hit_heavy = False; enemy_vx = 0
        enemy_katsuragi_mikiri_timer = 0
        if player_char == "black_jacket" and komai_armor_timer > 0:
            skill_text = "P2見切り！ しかしアーマーで怯まない"; skill_text_timer = 60
        else:
            player_stun = max(player_stun, KATSURAGI_MIKIRI_STUN)
            player_vx = 0; attack_timer = 0; komai_charge_frames = 0
            skill_text = "P2見切り！ 1秒スタン"; skill_text_timer = 65
        hitstop = max(hitstop, 5)
        spawn_clash_effect(enemy_x + 25, enemy_y + 35)
        print("P2見切り成功！ ダメージ無効＋相手1秒スタン")
    # 葛城・超必殺チャージ中はアーマー（ダメージは受けるが怯まずチャージが続く）
    if katsuragi_super_state == "charge" and player_hp < prev_player_hp and player_hp > 0:
        player_stun = 0; player_hit_heavy = False; player_vx = 0
    if enemy_katsuragi_super_state == "charge" and enemy_hp < prev_enemy_hp and enemy_hp > 0:
        enemy_stun = 0; enemy_hit_heavy = False; enemy_vx = 0
    # KOMAIカウンター/アーマー/チャージ中断の後処理（このフレームの被弾に対して）
    if frame_player_counter and player_hp < prev_player_hp and prev_player_hp > 0:
        incoming = prev_player_hp - player_hp
        player_hp = prev_player_hp
        game_over = False
        player_stun = 0
        player_hit_heavy = False
        komai_counter_timer = 0
        kmr_counter_timer = 0
        attack_timer = 24
        player_attack_total = 24
        player_attack_kind = "komai_counter_hit"
        counter_dmg = int(round(incoming * 1.5))
        enemy_hp = max(0, enemy_hp - counter_dmg)
        enemy_vx = 10 * facing
        enemy_velocity_y = -7
        enemy_on_ground = False
        enemy_stun = 32
        enemy_hit_heavy = True
        hitstop = 8
        shake = max(shake, 8)
        spawn_clash_effect(enemy_x + 25, enemy_y + 35)
        skill_text = f"カウンター！ {counter_dmg}"
        skill_text_timer = 75
        print("KOMAIカウンター成功！ 相手の技", incoming, "の1.5倍", counter_dmg, "P2 HP:", enemy_hp)
        if enemy_hp <= 0:
            game_over = True
            print("K.O.!")
    elif frame_player_charging and not frame_player_armor and player_hp < prev_player_hp and enemy_char != "beige_coat":
        # チャージ中に攻撃を食らうとひるんで中断
        # （GTの攻撃ではKOMAIは怯まない／アーマー付与中は中断しない）
        komai_charge_frames = 0
        attack_timer = 0
        player_stun = max(player_stun, 20)
        skill_text = "チャージ中断！"
        skill_text_timer = 50
        print("KOMAIチャージ中断！")
    elif frame_player_armor and player_hp < prev_player_hp and player_hp > 0 and komai_breathless_timer == 0:
        # スーパーアーマー: ダメージは受けるがひるまない
        player_stun = 0
        player_hit_heavy = False
        if komai_armor_timer > 0:
            # 付与中は全ての攻撃で吹き飛び・打ち上げもせず、チャージもそのまま続く
            player_vx = 0
            if velocity_y < 0:
                velocity_y = 0
            if player_y >= 300:
                player_y = 300
                on_ground = True
        else:
            player_vx = player_vx * 0.3
            if on_ground:
                velocity_y = min(velocity_y, 0)
        print("KOMAIスーパーアーマーで耐えた！")
    if frame_enemy_counter and enemy_hp < prev_enemy_hp and prev_enemy_hp > 0:
        incoming = prev_enemy_hp - enemy_hp
        enemy_hp = prev_enemy_hp
        game_over = False
        enemy_stun = 0
        enemy_hit_heavy = False
        enemy_komai_counter_timer = 0
        enemy_kmr_counter_timer = 0
        enemy_skill_cooldown = max(enemy_skill_cooldown, 70)
        counter_dmg = int(round(incoming * 1.5))
        player_hp = max(0, player_hp - counter_dmg)
        player_vx = -10 * facing
        velocity_y = -7
        on_ground = False
        player_stun = 32
        player_hit_heavy = True
        hitstop = 8
        shake = max(shake, 8)
        spawn_clash_effect(player_x + 25, player_y + 35)
        skill_text = f"P2 カウンター！ {counter_dmg}"
        skill_text_timer = 75
        print("P2 KOMAIカウンター成功！", incoming, "の1.5倍", counter_dmg, "P1 HP:", player_hp)
        if player_hp <= 0:
            game_over = True
            print("P1 K.O.!")
    elif frame_enemy_charging and not frame_enemy_armor and enemy_hp < prev_enemy_hp and player_char != "beige_coat":
        enemy_komai_charge_frames = 0
        enemy_stun = max(enemy_stun, 20)
        skill_text = "P2 チャージ中断！"
        skill_text_timer = 50
        print("P2 KOMAIチャージ中断！")
    elif frame_enemy_armor and enemy_hp < prev_enemy_hp and enemy_hp > 0 and enemy_komai_breathless_timer == 0:
        enemy_stun = 0
        enemy_hit_heavy = False
        if enemy_komai_armor_timer > 0:
            # 付与中は全ての攻撃で吹き飛び・打ち上げもせず、チャージもそのまま続く
            enemy_vx = 0
            if enemy_velocity_y < 0:
                enemy_velocity_y = 0
            if enemy_y >= 300:
                enemy_y = 300
                enemy_on_ground = True
        else:
            enemy_vx = enemy_vx * 0.3
            if enemy_on_ground:
                enemy_velocity_y = min(enemy_velocity_y, 0)
        print("P2 KOMAIスーパーアーマーで耐えた！")
    # GT影分身: 攻撃が当たったら無効化して、煙を出して相手の背後から湧く（3回まで）
    if gt_clone_charges > 0 and player_hp < prev_player_hp and prev_player_hp > 0 and not guarding:
        gt_clone_charges = gt_clone_charges - 1
        player_hp = prev_player_hp
        game_over = False
        player_stun = 0
        player_hit_heavy = False
        player_vx = 0
        velocity_y = 0
        on_ground = True
        player_y = 300
        gt_drill_timer = 0; gt_drum_timer = 0; gt_dropkick_timer = 0
        attack_timer = 0
        spawn_gt_smoke(player_x + 25, player_y + 35)
        behind = 1 if enemy_x >= player_x else -1
        new_x = max(0, min(750, enemy_x + behind * 130))
        if abs(new_x - enemy_x) < 90:
            new_x = max(0, min(750, enemy_x - behind * 130))
        player_x = new_x
        gt_clone_pose_timer = 25
        spawn_gt_smoke(player_x + 25, player_y + 35)
        skill_text = f"影分身！ 残り{gt_clone_charges}"
        skill_text_timer = 60
        print("影分身で無効化！ 残り", gt_clone_charges)
    if enemy_gt_clone_charges > 0 and enemy_hp < prev_enemy_hp and prev_enemy_hp > 0 and enemy_guard_timer == 0:
        enemy_gt_clone_charges = enemy_gt_clone_charges - 1
        enemy_hp = prev_enemy_hp
        game_over = False
        enemy_stun = 0
        enemy_hit_heavy = False
        enemy_vx = 0
        enemy_velocity_y = 0
        enemy_on_ground = True
        enemy_y = 300
        enemy_gt_drill_timer = 0; enemy_gt_drum_timer = 0; enemy_gt_dropkick_timer = 0
        enemy_skill_cooldown = max(enemy_skill_cooldown, 40)
        spawn_gt_smoke(enemy_x + 25, enemy_y + 35)
        behind = 1 if player_x >= enemy_x else -1
        new_x = max(0, min(750, player_x + behind * 130))
        if abs(new_x - player_x) < 90:
            new_x = max(0, min(750, player_x - behind * 130))
        enemy_x = new_x
        enemy_gt_clone_pose_timer = 25
        spawn_gt_smoke(enemy_x + 25, enemy_y + 35)
        skill_text = f"P2 影分身！ 残り{enemy_gt_clone_charges}"
        skill_text_timer = 60
        print("P2影分身で無効化！ 残り", enemy_gt_clone_charges)
    # GTは怯む: ガードしていない被弾（怯み発生）でドリル/ドラム/ドロップキック/急降下が中断する
    if player_char == "beige_coat" and player_hp < prev_player_hp and player_stun > 0:
        if gt_drill_timer > 0 or gt_drum_timer > 0 or gt_dropkick_timer > 0 or dive_kick_active:
            gt_drill_timer = 0; gt_drum_timer = 0; gt_dropkick_timer = 0
            dive_kick_active = False
            attack_timer = min(attack_timer, player_stun)
            print("GT被弾で怯んで技中断！")
    if enemy_char == "beige_coat" and enemy_hp < prev_enemy_hp and enemy_stun > 0:
        if enemy_gt_drill_timer > 0 or enemy_gt_drum_timer > 0 or enemy_gt_dropkick_timer > 0 or enemy_dive_active:
            enemy_gt_drill_timer = 0; enemy_gt_drum_timer = 0; enemy_gt_dropkick_timer = 0
            enemy_dive_active = False
            enemy_skill_cooldown = max(enemy_skill_cooldown, 30)
            print("P2 GT被弾で怯んで技中断！")
    # --- GAKI捌き: 相手の攻撃開始を検出して8フレームの受付を開く ---
    if player_char == "gray_hoodie" and intro_timer == 0 and cutin_timer == 0 and not game_over and gaki_super_timer == 0:
        _threat_btn = ""
        _windup_len = 18 if enemy_char == "black_jacket" else 16 if enemy_char == "white_tshirt" else 6 if enemy_char == "beige_coat" else 10
        _windup_start = max(0, params[difficulty]["interval"] - _windup_len)
        _kind_btn = ("L" if enemy_attack_kind == "curry"
                     else "J" if enemy_attack_kind in PUNCH_KINDS or enemy_attack_kind == "crouch_punch"
                     else "K")
        if (not training and enemy_stun == 0
                and gaki_snapshot.get("enemy_timer", 0) < _windup_start <= enemy_timer
                and enemy_attack_kind == gaki_snapshot.get("enemy_attack_kind")):
            _threat_btn = _kind_btn  # 通常技・カレーの予備動作開始
        elif (not training and enemy_stun == 0 and params[difficulty]["interval"] <= 12
                and enemy_timer < gaki_snapshot.get("enemy_timer", 0)):
            _threat_btn = _kind_btn  # INSANE/BEASTは予備動作が短いので次の攻撃決定が開始
        if two_player and p2_attack_timer > 0 and (gaki_snapshot.get("p2_attack_timer", 0) == 0
                                                   or p2_attack_kind != gaki_snapshot.get("p2_attack_kind")):
            if p2_attack_kind == "curry":
                _threat_btn = "L"
            elif p2_attack_kind in PUNCH_KINDS or p2_attack_kind == "crouch_punch":
                _threat_btn = "J"
            elif p2_attack_kind in KICK_KINDS or p2_attack_kind == "crouch_kick":
                _threat_btn = "K"
        if two_player and enemy_curry_active and not gaki_snapshot.get("enemy_curry_active"):
            _threat_btn = "L"
        for _var, _btn in (("enemy_flag_timer", "I"), ("enemy_mur_grab_startup", "U"),
                           ("enemy_mur_sword_thrust_timer", "I"),
                           ("enemy_komai_charge_frames", "L"), ("enemy_komai_fire_timer", "M"),
                           ("enemy_gt_drill_timer", "U"), ("enemy_gt_dropkick_timer", "O"),
                           ("enemy_kmr_lightning_timer", "U"),
                           ("enemy_katsuragi_mikiri_timer", "U"),
                           ("enemy_katsuragi_plant_timer", "I"),
                           ("enemy_kbtit_spin_timer", "I"), ("enemy_kbtit_plant_timer", "O"),
                           ("enemy_hideshi_buster_timer", "U")):
            if gaki_snapshot.get(_var, 0) == 0 and globals()[_var] > 0:
                _threat_btn = _btn
        if enemy_kbtit_spear is not None and not gaki_snapshot.get("enemy_kbtit_spear"):
            _threat_btn = "U"
        if cutin_owner == "enemy" and gaki_snapshot.get("cutin_owner") != "enemy":
            _threat_btn = "U" if cutin_kind == "beast" else "I" if cutin_kind == "ice_tea" else "SPACE"
        if _threat_btn:
            gaki_threat_button = _threat_btn
            gaki_threat_deadline = gaki_frame + GAKI_MIRROR_WINDOW
            gaki_threat_damage = 0
            gaki_threat_attempted = False
            if _pressed_btns == [_threat_btn] and player_sleep_timer == 0 and mur_grab_state == "":
                # 攻撃開始と同じフレームに同じボタンを押していた場合も成功
                gaki_threat_button = ""
                player_mirror_timer = max(player_mirror_timer, 140 if _threat_btn in ("L", "SPACE") else 60)
                gaki_register_success("player")
    # --- GAKI捌き成功中: ダメージ・睡眠・つかみを無効化（多段技は全部0） ---
    if player_char == "gray_hoodie" and player_mirror_timer > 0:
        if player_sleep_timer > gaki_snapshot.get("player_sleep_timer", 0):
            player_sleep_timer = 0
            print("捌きでアイスティー無効！")
        if mur_grab_state == "enemy" and gaki_snapshot.get("mur_grab_state") != "enemy":
            mur_grab_state = ""
            mur_grab_timer = 0
            print("捌きでつかみ無効！")
        if player_hp < prev_player_hp:
            player_hp = prev_player_hp
            game_over = False
            player_stun = 0
            player_hit_heavy = False
            player_vx = 0
            player_guard_hit_timer = 0
            player_mirror_timer = min(player_mirror_timer, 20)  # 多段技の続きだけ受ける
            spawn_clash_effect(player_x + 25, player_y + 35)
            print("捌きでダメージ0！ P1 HP:", player_hp)
    elif gaki_threat_button and player_hp < prev_player_hp:
        gaki_threat_damage = gaki_threat_damage + (prev_player_hp - player_hp)
    if two_player and enemy_char == "gray_hoodie" and enemy_gaki_threat_button and enemy_hp < prev_enemy_hp:
        enemy_gaki_threat_damage = enemy_gaki_threat_damage + (prev_enemy_hp - enemy_hp)
    if enemy_char == "gray_hoodie" and enemy_mirror_timer > 0:
        if enemy_sleep_timer > gaki_snapshot.get("enemy_sleep_timer", 0):
            enemy_sleep_timer = 0
            print("P2捌きでアイスティー無効！")
        if mur_grab_state == "player" and gaki_snapshot.get("mur_grab_state") != "player":
            mur_grab_state = ""
            mur_grab_timer = 0
            print("P2捌きでつかみ無効！")
        if enemy_hp < prev_enemy_hp:
            enemy_hp = prev_enemy_hp
            game_over = False
            enemy_stun = 0
            enemy_hit_heavy = False
            enemy_vx = 0
            enemy_guard_timer = 0
            enemy_mirror_timer = min(enemy_mirror_timer, 20)
            spawn_clash_effect(enemy_x + 25, enemy_y + 35)
            print("P2捌きでダメージ0！ P2 HP:", enemy_hp)
    # --- GAKI自動超必殺: ロケットランチャー＆マシンガン（確定勝利） ---
    if gaki_super_timer > 0 and cutin_timer == 0:
        gaki_super_timer = gaki_super_timer - 1
        _owner_player = gaki_super_owner == "player"
        _ox, _oy = (player_x, player_y) if _owner_player else (enemy_x, enemy_y)
        _tx, _ty = (enemy_x, enemy_y) if _owner_player else (player_x, player_y)
        _dir = 1 if _tx >= _ox else -1
        if _owner_player:
            enemy_stun = max(enemy_stun, 5); enemy_vx = 0
            player_mirror_timer = max(player_mirror_timer, 5)
            attack_timer = max(attack_timer, 5); player_attack_kind = "gaki_super"
        else:
            player_stun = max(player_stun, 5); player_vx = 0
            enemy_mirror_timer = max(enemy_mirror_timer, 5)
        if gaki_super_timer % 4 == 0:
            gaki_bullets.append([_ox + 25 + _dir * 45, _oy + 18 + random.randint(-8, 8), _dir * 15, 0, gaki_super_owner])
        if gaki_super_timer % 24 == 0:
            gaki_rockets.append([_ox + 25 + _dir * 40, _oy - 18, _dir * 8, -1, gaki_super_owner])
        for _proj, _dmg in [(b, 5) for b in gaki_bullets[:]] + [(r, 20) for r in gaki_rockets[:]]:
            _cx, _cy = _tx + 25, _ty + 35
            _proj[3] = max(-6, min(6, (_cy - _proj[1]) * 0.12))  # 追尾して必中
            _proj[0] = _proj[0] + _proj[2]
            _proj[1] = _proj[1] + _proj[3]
            if abs(_proj[0] - _cx) < 34 and abs(_proj[1] - _cy) < 48:
                (_proj_list := gaki_bullets if _dmg == 5 else gaki_rockets).remove(_proj)
                spawn_clash_effect(_proj[0], _proj[1])
                shake = max(shake, 4)
                if _owner_player:
                    enemy_hp = max(0, enemy_hp - _dmg)
                    enemy_hit_heavy = True
                else:
                    player_hp = max(0, player_hp - _dmg)
                    player_hit_heavy = True
            elif _proj[0] < -60 or _proj[0] > 860:
                (gaki_bullets if _dmg == 5 else gaki_rockets).remove(_proj)
        if gaki_super_timer == 0:
            # 確定勝利: 残りHPも全部削って試合を決める
            if _owner_player:
                enemy_hp = 0
                if not training:
                    player_wins = max(player_wins, 1) if not round_counted else 2
            else:
                player_hp = 0
                if not training:
                    enemy_wins = max(enemy_wins, 1) if not round_counted else 2
            game_over = True
            if not training and (player_wins >= wins_needed() or enemy_wins >= wins_needed()):
                # ラウンド集計後に確定勝利した場合も、試合終了後3秒ロックをここで開始
                match_end_lock_timer = 180
                request_rematch = False
                super_gauge = 0
                enemy_super_gauge = 0
            gaki_rockets = []; gaki_bullets = []
            spawn_clash_effect(_tx + 25, _ty + 35)
            shake = max(shake, 10)
            print(("P1" if _owner_player else "P2") + " ロケットランチャー＆マシンガンで確定勝利！")
    if game_over and not training and (player_hp <= 0 or enemy_hp <= 0):
        if ko_timer == 0:
            ko_vy = -7
            if enemy_hp <= 0:
                enemy_vx = 7 * facing
            else:
                player_vx = -7 * facing
        ko_timer = ko_timer + 1
        ko_angle = min(85, ko_timer * 1.4)
        if enemy_hp <= 0:
            enemy_x = max(0, min(750, enemy_x + enemy_vx))
            enemy_vx = enemy_vx * 0.96
            enemy_y = enemy_y + ko_vy
            ko_vy = ko_vy + 0.35
            if enemy_y >= 300:
                enemy_y = 300
                ko_vy = 0
        else:
            player_x = max(0, min(750, player_x + player_vx))
            player_vx = player_vx * 0.96
            player_y = player_y + ko_vy
            ko_vy = ko_vy + 0.35
            if player_y >= 300:
                player_y = 300
                ko_vy = 0
    dealt = prev_enemy_hp - enemy_hp
    if dealt > 0 and not training:
        # GTは20秒の自動回復に加え、攻撃を当てても0.85倍で増える。MUR/YAJUは0.65倍、Shankhは0.9倍
        _gain_mult = GAUGE_GAIN_MULT.get(player_char, 1.0)
        super_gauge = min(100, super_gauge + dealt * 0.8 * _gain_mult)
    player_dealt = prev_player_hp - player_hp
    if player_dealt > 0 and not training:
        _gain_mult = GAUGE_GAIN_MULT.get(enemy_char, 1.0)
        enemy_super_gauge = min(100, enemy_super_gauge + player_dealt * 0.8 * _gain_mult)
    # コンボ集計（P1）: のけぞり中の追撃で数え、合計は実際に減ったHPで数える。
    # ガードの削り・GT/GAKIの怯まない当たりではコンボは始まらない。
    _gt_rush = player_char == "beige_coat" and dealt >= 6  # GTは怯ませない代わり高速ラッシュで数える（ガード削りは除く）
    if _gt_rush or (dealt > 0 and ((combo_active and _frame_start_enemy_stun > 0) or enemy_stun > 0)):
        if (_gt_rush and combo_timer > 0 and combo_count > 0) or (combo_active and _frame_start_enemy_stun > 0):
            combo_count = combo_count + 1
        else:
            combo_count = 1
            combo_damage = 0
        combo_damage = combo_damage + dealt
        combo_active = True
        combo_timer = 55 if _gt_rush else COMBO_DISPLAY_LINGER_FRAMES
        if training:
            damage_popups.append([dealt, enemy_x + 25, enemy_y - 30, 60])
    elif combo_active and enemy_stun <= 0 and player_char not in ("beige_coat", "gray_hoodie"):
        # のけぞり終了＝コンボ途切れ。表示だけ少し残してから消す
        combo_active = False
        combo_timer = COMBO_DISPLAY_LINGER_FRAMES
    if combo_active and player_char in ("beige_coat", "gray_hoodie") and combo_timer > 0 and dealt == 0:
        combo_timer = combo_timer - 1
        if combo_timer == 0:
            combo_active = False; combo_count = 0; combo_damage = 0
    if not combo_active and combo_timer > 0:
        combo_timer = combo_timer - 1
        if combo_timer == 0:
            combo_count = 0
            combo_damage = 0
    # コンボ集計（P2）: 2P VSの人間P2用にP1と対称。CPU戦では表示も補正も使わない
    _gt_rush2 = enemy_char == "beige_coat" and player_dealt >= 6
    if _gt_rush2 or (player_dealt > 0 and ((p2_combo_active and _frame_start_player_stun > 0) or player_stun > 0)):
        if (_gt_rush2 and p2_combo_timer > 0 and p2_combo_count > 0) or (p2_combo_active and _frame_start_player_stun > 0):
            p2_combo_count = p2_combo_count + 1
        else:
            p2_combo_count = 1
            p2_combo_damage = 0
        p2_combo_damage = p2_combo_damage + player_dealt
        p2_combo_active = True
        p2_combo_timer = 55 if _gt_rush2 else COMBO_DISPLAY_LINGER_FRAMES
    elif p2_combo_active and player_stun <= 0 and enemy_char not in ("beige_coat", "gray_hoodie"):
        p2_combo_active = False
        p2_combo_timer = COMBO_DISPLAY_LINGER_FRAMES
    if p2_combo_active and enemy_char in ("beige_coat", "gray_hoodie") and p2_combo_timer > 0 and player_dealt == 0:
        p2_combo_timer = p2_combo_timer - 1
        if p2_combo_timer == 0:
            p2_combo_active = False; p2_combo_count = 0; p2_combo_damage = 0
    if not p2_combo_active and p2_combo_timer > 0:
        p2_combo_timer = p2_combo_timer - 1
        if p2_combo_timer == 0:
            p2_combo_count = 0
            p2_combo_damage = 0
    if training:
        player_hp = player_max_hp()
        enemy_hp = enemy_max_hp()
        game_over = False
    if shake > 0:
        shake_x = random.randint(-4,4)
        shake_y =random.randint(-4,4)
        shake = shake - 1
    else:
        shake_x = 0
        shake_y = 0
    draw_stage_background()
    draw_ground_shadow(player_x, player_y)
    draw_ground_shadow(enemy_x, enemy_y)
    # 葛城が地面に突き刺した刀（素手中。近くでI/T/Pを押すと拾える）
    for _sword_x, _enemy_sword in ((katsuragi_sword_x, False), (enemy_katsuragi_sword_x, True)):
        if _sword_x is not None:
            _simg = katsuragi_skill_sprites.get("sword_planted")
            if _simg is not None:
                if _enemy_sword:
                    _simg = get_enemy_katsuragi_skill_image("sword_planted")
                _simg = pygame.transform.smoothscale(_simg, (64, 96))
                screen.blit(_simg, (_sword_x - 32, 284))
            else:
                pygame.draw.line(screen, (220, 235, 255), (_sword_x, 300), (_sword_x, 378), 5)
                pygame.draw.line(screen, (60, 40, 30), (_sword_x - 10, 306), (_sword_x + 10, 306), 5)
            _st = small_font.render("刀", True, (255, 240, 180))
            screen.blit(_st, (_sword_x - _st.get_width() // 2, 256))
    # kbtitの槍（飛翔中・刺さった槍）と超必殺の格子槍
    for _sp in (kbtit_spear, enemy_kbtit_spear):
        if _sp is not None:
            if _sp[3] == "stuck":
                draw_stuck_spear(_sp[0])
            else:
                draw_spear_projectile(_sp[0], _sp[1], _sp[2])
    if kbtit_super_timer > 0 or enemy_kbtit_super_timer > 0 or kbtit_super_spears:
        # 格子の線（縦80px間隔＋横線）の上を金槍が降る
        _grid = pygame.Surface((800, 450), pygame.SRCALPHA)
        for _gx in range(40, 801, 80):
            pygame.draw.line(_grid, (255, 230, 150, 70), (_gx, 30), (_gx, 392), 1)
        for _gy in range(60, 393, 80):
            pygame.draw.line(_grid, (255, 230, 150, 50), (20, _gy), (780, _gy), 1)
        screen.blit(_grid, (0, 0))
        for _sp in kbtit_super_spears:
            draw_spear_projectile(_sp[0], _sp[1], 1, sacred=True, vertical=True)
        _glow = pygame.Surface((800, 450), pygame.SRCALPHA)
        _glow.fill((255, 225, 140, 30))
        screen.blit(_glow, (0, 0))
    ticks = pygame.time.get_ticks()
    if game_over and player_hp <= 0:
        player_pose = "ko" if ko_timer > 60 else "hit_heavy"
    elif player_down_timer > 0 and on_ground:
        player_pose = "ko"  # 転倒中は寝た姿
    elif player_mirror_pose_timer > 0:
        player_pose = "guard"
    elif guarding or player_guard_hit_timer > 0:
        player_pose = "guard"
    elif player_stun > 0:
        player_pose = "hit_heavy" if player_hit_heavy else ("hit" if player_stun > 6 else "hit_mid")
    elif curry_pose_timer > 0:
        player_pose = "curry_windup" if curry_pose_timer > 18 else ("curry" if curry_pose_timer > 8 else "curry_follow")
    elif attack_timer > 0 and player_attack_kind in ("jump_kick", "dive_kick"):
        player_pose = "jump_kick"
    elif attack_timer > 0 and player_attack_kind == "back_punch":
        player_pose = "uppercut"
    elif attack_timer > 0 and player_attack_kind == "heavy_punch":
        player_pose = "heavy_punch"
    elif attack_timer > 0 and player_attack_kind == "heavy_kick":
        player_pose = "heavy_kick"
    elif attack_timer > 0 and player_attack_kind == "air_punch":
        player_pose = "air_punch"
    elif attack_timer > 0 and player_attack_kind == "forward_punch":
        player_pose = "step_punch"
    elif attack_timer > 0 and player_attack_kind == "forward_kick":
        player_pose = "step_kick"
    elif attack_timer > 0 and player_attack_kind == "crouch_punch":
        player_pose = "crouch_punch" if attack_timer > player_attack_total // 2 else "crouch_punch_mid"
    elif attack_timer > 0 and player_attack_kind == "crouch_kick":
        player_pose = "crouch_kick" if attack_timer > player_attack_total // 2 else "crouch_kick_mid"
    elif attack_timer > 0 and player_attack_kind in KICK_KINDS:
        seq = min(7, (player_attack_total - attack_timer) * 8 // max(1, player_attack_total))
        player_pose = f"kick_seq{seq + 1}"
    elif attack_timer > 0:
        seq = min(7, (player_attack_total - attack_timer) * 8 // max(1, player_attack_total))
        player_pose = f"punch_seq{seq + 1}"
    elif guarding:
        player_pose = "guard"
    elif crouching:
        player_pose = "crouch" if (ticks // 400) % 2 == 0 else "crouch_mid"
    elif dash_timer > 0:
        player_pose = "dash" if dash_timer > 6 else "dash_mid"
    elif not on_ground:
        player_pose = "jump"
    elif keys[pygame.K_a] or keys[pygame.K_d]:
        player_pose = ["walk","walk2","walk3","walk4","walk5","walk6","walk7"][(ticks // 100) % 7]
    else:
        player_pose = ["idle","idle2","idle3","idle4","idle5","idle6","idle7"][(ticks // 160) % 7]
    player_img = sprites[player_char][player_pose]
    if player_char == "blue_glasses":
        if flag_timer > 0 and flag_pose_name(flag_timer) in shankh_skill_sprites:
            player_img = shankh_skill_sprites[flag_pose_name(flag_timer)]
        elif shankh_parry_timer > 0 and "parry" in shankh_skill_sprites:
            player_img = shankh_skill_sprites["parry"]
        elif curry_pose_timer > 0 and "mouth_curry" in shankh_skill_sprites:
            player_img = shankh_skill_sprites["mouth_curry"]
        elif attack_timer > 0 and player_attack_kind == "curry_fist" and "curry_fist" in shankh_skill_sprites:
            player_img = shankh_skill_sprites["curry_fist"]
    if player_char == "white_tshirt":
        if mur_grab_state == "player":
            player_img = sprites[player_char]["punch" if mur_pummel_timer > 0 else "step_punch"]
        elif mur_sword_thrust_timer > 0 and arm_sword_pose_name(mur_sword_thrust_timer) in mur_skill_sprites:
            player_img = mur_skill_sprites[arm_sword_pose_name(mur_sword_thrust_timer)]
        elif mur_grab_startup > 0 or mur_sword_thrust_timer > 0:
            player_img = sprites[player_char]["step_punch"]
        elif attack_timer > 0 and player_attack_kind == "mur_barrier":
            player_img = sprites[player_char]["guard"]
    player_komai_pose = ""
    if player_char == "black_jacket":
        if komai_breathless_timer > 0:
            player_komai_pose = "breathless"
        elif komai_tackle_timer > 0:
            # 本人が肩を前に出して走る。2枚を交互に切り替えて走行アニメーション
            player_komai_pose = "shoulder_tackle" if (ticks // 110) % 2 == 0 else "shoulder_tackle2"
        elif komai_fire_timer > 0:
            player_komai_pose = "koma_fire"
        elif komai_cola_timer > 0:
            player_komai_pose = "cola"
        elif komai_counter_timer > 0:
            player_komai_pose = "counter"
        elif komai_charge_frames > 0:
            # チャージ中は2枚を交互に切り替えて、溜めている動きを付ける
            player_komai_pose = "charge" if (ticks // 100) % 2 == 0 else "charge2"
        elif komai_charge_release_timer > 0:
            player_komai_pose = "charge2"
        if player_komai_pose:
            if player_komai_pose in komai_skill_sprites:
                player_img = komai_skill_sprites[player_komai_pose]
            else:
                player_img = sprites[player_char][{"breathless":"crouch","shoulder_tackle":"dash","shoulder_tackle2":"dash_mid","cola":"curry","counter":"guard","charge":"guard","charge2":"guard","koma_fire":"curry"}[player_komai_pose]]
    player_gt_pose = ""
    if player_char == "beige_coat":
        if gt_drill_timer > 0:
            player_gt_pose = "drill"
        elif gt_drum_timer > 0:
            player_gt_pose = "drum"
        elif gt_dropkick_timer > 0:
            player_gt_pose = "dropkick"
        elif gt_clone_pose_timer > 0:
            player_gt_pose = "clone"
        if player_gt_pose:
            if player_gt_pose in gt_skill_sprites:
                player_img = gt_skill_sprites[player_gt_pose]
            else:
                player_img = sprites[player_char][{"drill":"dash","drum":"curry","dropkick":"jump_kick","clone":"crouch"}[player_gt_pose]]
    player_kmr_pose = ""
    if player_char == "long_coat":
        if kmr_barrage_timer > 0:
            player_kmr_pose = "barrage"
        elif kmr_lightning_timer > 14:
            player_kmr_pose = "lightning"
        elif kmr_counter_timer > 0:
            player_kmr_pose = "counter"
        if player_kmr_pose:
            if player_kmr_pose in kmr_skill_sprites:
                player_img = kmr_skill_sprites[player_kmr_pose]
            else:
                player_img = sprites[player_char][{"lightning":"curry","barrage":"punch","counter":"guard"}[player_kmr_pose]]
    player_yaju_pose = ""
    if player_char == "blue_suit":
        if yaju_transform_timer > 0:
            player_yaju_pose = "beast"
        elif yaju_ice_tea_timer > 0 and not yaju_beast:
            player_yaju_pose = "ice_tea"
        elif yaju_beast:
            # ビースト化中はジャンプ・しゃがみ・攻撃・ガード・被弾・KOまで全部獣姿
            player_yaju_pose = beast_pose_for(player_pose, ticks, player_attack_kind)
        if player_yaju_pose:
            if player_yaju_pose in yaju_skill_sprites:
                player_img = yaju_skill_sprites[player_yaju_pose]
            elif player_yaju_pose in ("beast", "beast_attack", "ice_tea"):
                player_img = sprites[player_char][{"beast":"dash","beast_attack":"punch","ice_tea":"curry"}[player_yaju_pose]]
            else:
                player_img = sprites[player_char][beast_fallback_pose(player_yaju_pose)]
                player_yaju_pose = ""
    player_katsuragi_pose = ""
    if player_char == "katana":
        if katsuragi_super_state == "charge":
            player_katsuragi_pose = "super_charge"
        elif katsuragi_super_state in ("dash1", "dash2"):
            player_katsuragi_pose = "super_dash"
        elif katsuragi_mikiri_timer > 0:
            player_katsuragi_pose = "mikiri"
        elif katsuragi_plant_timer > 0:
            player_katsuragi_pose = "plant_sword" if katsuragi_plant_pending == "plant" else "pickup_sword"
        elif katsuragi_barehand and player_pose not in ("ko", "hit", "hit_mid", "hit_heavy"):
            if player_pose == "guard":
                player_katsuragi_pose = "barehand_guard"
            elif player_pose.startswith("crouch"):
                player_katsuragi_pose = "barehand_crouch"
            elif attack_timer > 0 and player_attack_kind in KICK_KINDS + ("crouch_kick",):
                player_katsuragi_pose = "barehand_kick"
            elif attack_timer > 0:
                player_katsuragi_pose = "barehand_punch"
            elif player_pose.startswith("walk"):
                player_katsuragi_pose = "barehand_walk"
            else:
                player_katsuragi_pose = "barehand_idle"
        if player_katsuragi_pose in katsuragi_skill_sprites:
            player_img = katsuragi_skill_sprites[player_katsuragi_pose]
        elif player_katsuragi_pose:
            player_katsuragi_pose = ""  # 画像が無い旧zipでは通常ポーズで代用
    if player_char == "spear":
        if kbtit_super_timer > 0:
            _gp = ["goddess1", "goddess2", "goddess3", "goddess4"][min(3, (240 - kbtit_super_timer) // 60)]
            if _gp in kbtit_skill_sprites:
                player_img = kbtit_skill_sprites[_gp]
        elif kbtit_spin_timer > 0:
            _sp2 = ["spin1", "spin2", "spin3"][((150 - kbtit_spin_timer) // 3) % 3]
            if _sp2 in kbtit_skill_sprites:
                player_img = kbtit_skill_sprites[_sp2]
        elif player_attack_kind == "kbtit_throw" and attack_timer > 0:
            # 投げるまでは槍あり、投げた後は素手のフォロースルー
            _tp = "throw_windup" if attack_timer > 18 else "barehand_throw_follow"
            if _tp in kbtit_skill_sprites:
                player_img = kbtit_skill_sprites[_tp]
        elif kbtit_plant_timer > 0 or kbtit_barehand:
            _bp = kbtit_barehand_pose_name(player_pose, player_attack_kind,
                                           kbtit_plant_timer, kbtit_plant_pending)
            if black_flash_timer > 18 and black_flash_owner == "player":
                _bp = "barehand_black_flash"
            if _bp in kbtit_skill_sprites:
                player_img = kbtit_skill_sprites[_bp]
    if player_char == "gym" and hideshi_rage:
        _rp = {"idle":"rage_idle","guard":"rage_guard","crouch":"rage_crouch","crouch_mid":"rage_crouch",
               "jump":"rage_jump","dash":"rage_dash","dash_mid":"rage_dash","hit":"rage_hit","hit_mid":"rage_hit",
               "hit_heavy":"rage_hit_heavy","ko":"rage_ko","heavy_punch":"rage_heavy_punch",
               "heavy_kick":"rage_heavy_kick","uppercut":"rage_uppercut","step_punch":"rage_step_punch",
               "crouch_punch":"rage_crouch_punch","crouch_kick":"rage_crouch_kick","air_punch":"rage_jump",
               "jump_kick":"rage_jump"}.get(player_pose)
        if player_pose.startswith("walk"):
            _rp = "rage_walk"
        elif player_pose.startswith("idle"):
            _rp = "rage_idle" if (ticks // 200) % 2 == 0 else "rage_idle2"
        elif player_pose.startswith("punch_seq"):
            _rp = "rage_punch"
        elif player_pose.startswith("kick_seq"):
            _rp = "rage_kick"
        if hideshi_rage_timer > 0:
            _rp = "rage_transform"
        if _rp in hideshi_skill_sprites:
            player_img = hideshi_skill_sprites[_rp]
    if player_down_timer > 0 and on_ground and not game_over:
        # 転倒中は寝た姿を優先（他スキルのポーズで上書きしない）
        if player_char == "blue_suit" and yaju_beast and "beast_ko" in yaju_skill_sprites:
            player_img = yaju_skill_sprites["beast_ko"]
            player_yaju_pose = "beast_ko"
        elif player_char == "spear" and kbtit_barehand and "barehand_ko" in kbtit_skill_sprites:
            player_img = kbtit_skill_sprites["barehand_ko"]
            player_yaju_pose = ""
        else:
            player_img = sprites[player_char]["ko"]
            player_yaju_pose = ""
        player_komai_pose = ""; player_gt_pose = ""; player_kmr_pose = ""; player_katsuragi_pose = ""
    if player_sleep_timer > 0:
        # 眠っている間は倒れた姿（ビースト化していても眠る。獣姿のまま倒れる）
        if player_char == "blue_suit" and yaju_beast and "beast_ko" in yaju_skill_sprites:
            player_img = yaju_skill_sprites["beast_ko"]
            player_yaju_pose = "beast_ko"
        elif player_char == "spear" and kbtit_barehand and "barehand_ko" in kbtit_skill_sprites:
            player_img = kbtit_skill_sprites["barehand_ko"]
            player_yaju_pose = ""
        else:
            player_img = sprites[player_char]["ko"]
            player_yaju_pose = ""
    player_guard_walking = (player_pose == "guard" and on_ground and not crouching and
                            (keys[pygame.K_a] or keys[pygame.K_d] or dash_timer > 0 or abs(player_vx) > 0.5))
    if player_guard_walking and not player_yaju_pose and not player_katsuragi_pose and not (player_char == "spear" and kbtit_barehand):
        player_img = get_guard_walk_image(player_char, ticks)
    elif player_pose.startswith("walk") and walk_frames and player_char == "blue_glasses":
        player_img = walk_frames[(ticks // 80) % len(walk_frames)]
    player_draw_x = player_x - 52
    player_draw_y = player_y - 54
    player_flag_pose = player_char == "blue_glasses" and flag_timer > 0 and flag_pose_name(flag_timer) in shankh_skill_sprites
    player_arm_sword_pose = player_char == "white_tshirt" and mur_sword_thrust_timer > 0 and arm_sword_pose_name(mur_sword_thrust_timer) in mur_skill_sprites
    if player_komai_pose == "koma_fire" and player_komai_pose in komai_skill_sprites:
        player_img = pygame.transform.smoothscale(player_img, (240, 140))
        player_draw_x = player_x + 25 - (70 if facing == 1 else 170)
        player_draw_y = player_y - 60
    elif player_komai_pose and player_komai_pose in komai_skill_sprites:
        _kw = max(1, int(player_img.get_width() * 125 / player_img.get_height()))
        player_img = pygame.transform.smoothscale(player_img, (_kw, 125))
        player_draw_x = player_x + 25 - _kw // 2
        player_draw_y = player_y - 45
        if komai_charge_frames > 0:
            # 溜めるほど小刻みに震える
            _shake = 1 + int(3 * komai_charge_frames / KOMAI_CHARGE_MAX)
            player_draw_x += _shake if (ticks // 50) % 2 == 0 else -_shake
            player_draw_y += 2 if (ticks // 100) % 2 == 0 else -1
        elif komai_tackle_timer > 0:
            player_draw_y += -3 if (ticks // 110) % 2 == 0 else 2  # 走りの上下動
    elif player_gt_pose and player_gt_pose in gt_skill_sprites:
        _gw = max(1, int(player_img.get_width() * 125 / player_img.get_height()))
        player_img = pygame.transform.smoothscale(player_img, (_gw, 125))
        player_draw_x = player_x + 25 - _gw // 2
        player_draw_y = player_y - 45
        if player_gt_pose == "drill":
            # 回転しながら突っ込む感じに小刻みに傾ける
            player_img = pygame.transform.rotate(player_img, (12 if (ticks // 45) % 2 == 0 else -12))
            player_draw_x = player_x + 25 - player_img.get_width() // 2
            player_draw_y = player_y + 18 - player_img.get_height() // 2
        elif player_gt_pose == "drum":
            player_draw_y += -3 if (ticks // 90) % 2 == 0 else 2  # ドラムを叩く上下動
    elif player_kmr_pose and player_kmr_pose in kmr_skill_sprites:
        _kh = 158 if player_kmr_pose == "lightning" else 132
        _kw = max(1, int(player_img.get_width() * _kh / player_img.get_height()))
        player_img = pygame.transform.smoothscale(player_img, (_kw, _kh))
        player_draw_x = player_x + 25 - _kw // 2
        player_draw_y = player_y + 80 - _kh
        if player_kmr_pose == "barrage":
            player_draw_x += 3 if (ticks // 45) % 2 == 0 else -3  # 連打の震え
    elif player_yaju_pose and player_yaju_pose in yaju_skill_sprites:
        if player_yaju_pose in ("beast", "beast_attack", "ice_tea"):
            _yh = 152 if player_yaju_pose == "beast" else 142 if player_yaju_pose == "beast_attack" else 138
        else:
            # 新ポーズは高さ300基準で作ってあるので、しゃがみ/KOの低さもそのまま出る
            _yh = max(36, int(player_img.get_height() * 152 / 300))
        _yw = max(1, int(player_img.get_width() * _yh / player_img.get_height()))
        if _yw > 195:  # KOなど横に長いポーズは幅で抑える
            _yh = max(30, int(_yh * 195 / _yw)); _yw = 195
        player_img = pygame.transform.smoothscale(player_img, (_yw, _yh))
        player_draw_x = player_x + 25 - _yw // 2
        player_draw_y = player_y + 80 - _yh
        if yaju_transform_timer > 0:
            player_draw_x += 3 if (ticks // 45) % 2 == 0 else -3  # 変身の震え
    elif player_flag_pose or player_arm_sword_pose:
        player_img = pygame.transform.smoothscale(player_img, (256, 224))
        player_draw_x = player_x - 75
        player_draw_y = player_y - 144
    elif crouching or player_pose.startswith("crouch"):
        # 縦だけ潰さず縦横比を保って等倍縮小。中心と足元(player_y+80)を通常時とそろえる
        player_img = pygame.transform.smoothscale(player_img, (110, 96))
        player_draw_x = player_x - 30
        player_draw_y = player_y - 16
    else:
        player_img = pygame.transform.smoothscale(player_img, (154, 134))
    _player_dir = (katsuragi_super_dir if katsuragi_super_state in ("charge", "dash1", "dash2")
                   else kmr_barrage_dir if player_kmr_pose == "barrage"
                   else komai_tackle_dir if player_komai_pose.startswith("shoulder_tackle")
                   else gt_drill_dir if player_gt_pose == "drill"
                   else gt_dropkick_dir if player_gt_pose == "dropkick" else facing)
    if _player_dir == -1:
        player_img = pygame.transform.flip(player_img,True,False)
    if attack_timer > 0 and player_attack_kind == "dive_kick" and player_yaju_pose != "beast_dive_kick":
        player_img = pygame.transform.rotate(player_img, -28 * facing)
        player_draw_x = player_x - 62
        player_draw_y = player_y - 64
    if game_over and player_hp <= 0 and 0 < ko_timer <= 60:
        # 倒れる途中だけ回転させる。ko画像自体が寝ている姿なので、回し続けると逆さまに立ってしまう
        center = (player_x + 25, player_draw_y + 67 - ko_angle / 85 * 10)
        player_img = grade_character(pygame.transform.rotate(player_img, ko_angle * facing))
        blit_character(player_img, player_img.get_rect(center=center).topleft)
    elif katsuragi_super_state != "wait":  # 超必殺: 壁に消えている間は描かない
        if gt_clone_charges > 0 and not player_gt_pose:
            for _off in (-58, 58)[:gt_clone_charges]:
                _ghost = player_img.copy()
                _ghost.set_alpha(85)
                screen.blit(_ghost, (player_draw_x + _off, player_draw_y))
        blit_character(grade_character(player_img),(player_draw_x + (shake_x if player_stun > 0 and player_guard_hit_timer == 0 else 0),player_draw_y))
    if player_char == "spear" and kbtit_barehand and not game_over:
        draw_barehand_aura(player_x, player_y, facing, player_attack_kind if attack_timer > 0 else "", ticks)
    if player_char == "spear" and kbtit_spin_timer > 0 and not game_over:
        draw_kbtit_spin_effect(player_x + 25, player_y + 18, kbtit_spin_timer, facing)
    windup_len = 18 if enemy_char == "black_jacket" else 16 if enemy_char == "white_tshirt" else 6 if enemy_char == "beige_coat" else 10
    windup_start = max(0, params[difficulty]["interval"] - windup_len)
    in_windup = (not game_over and enemy_stun == 0 and (enemy_timer >= windup_start
                 or (two_player and p2_attack_timer > 0 and enemy_attack_kind in ATTACKS)))
    if two_player and p2_attack_timer > 0:
        windup_seq = min(7, int(max(0, p2_attack_total - p2_attack_timer) * 8 // max(1, p2_attack_total)))
    else:
        windup_seq = min(7, int(max(0, enemy_timer - windup_start) * 8 // windup_len))
    if game_over and enemy_hp <= 0:
        enemy_pose = "ko" if ko_timer > 60 else "hit_heavy"
    elif enemy_down_timer > 0 and enemy_on_ground:
        enemy_pose = "ko"  # 転倒中は寝た姿
    elif enemy_mirror_pose_timer > 0:
        enemy_pose = "guard"
    elif enemy_guard_timer > 0 or p2_guarding or enemy_parry_timer > 0:
        enemy_pose = "guard"
    elif enemy_stun > 0:
        enemy_pose = "hit_heavy" if enemy_hit_heavy else ("hit" if enemy_stun > 6 else "hit_mid")
    elif enemy_curry_pose_timer > 0:
        enemy_pose = "curry_windup" if enemy_curry_pose_timer > 18 else ("curry" if enemy_curry_pose_timer > 8 else "curry_follow")
    elif in_windup and enemy_attack_kind == "curry":
        enemy_pose = "curry_windup"
    elif in_windup and enemy_attack_kind == "crouch_punch":
        enemy_pose = "crouch_punch" if windup_seq < 4 else "crouch_punch_mid"
    elif in_windup and enemy_attack_kind == "crouch_kick":
        enemy_pose = "crouch_kick" if windup_seq < 4 else "crouch_kick_mid"
    elif in_windup and enemy_attack_kind in ("jump_kick", "dive_kick"):
        enemy_pose = "jump_kick"
    elif in_windup and enemy_attack_kind == "back_punch":
        enemy_pose = "uppercut"
    elif in_windup and enemy_attack_kind == "heavy_punch":
        enemy_pose = "heavy_punch"
    elif in_windup and enemy_attack_kind == "heavy_kick":
        enemy_pose = "heavy_kick"
    elif in_windup and enemy_attack_kind == "air_punch":
        enemy_pose = "air_punch"
    elif in_windup and enemy_attack_kind == "forward_punch":
        enemy_pose = "step_punch"
    elif in_windup and enemy_attack_kind == "forward_kick":
        enemy_pose = "step_kick"
    elif in_windup and enemy_attack_kind in PUNCH_KINDS:
        enemy_pose = f"punch_seq{windup_seq + 1}"
    elif in_windup and enemy_attack_kind in KICK_KINDS:
        enemy_pose = f"kick_seq{windup_seq + 1}" if enemy_on_ground else "jump_kick"
    elif enemy_crouching:
        enemy_pose = "crouch" if (ticks // 400) % 2 == 0 else "crouch_mid"
    elif enemy_dash_timer > 0:
        enemy_pose = "dash" if enemy_dash_timer > 6 else "dash_mid"
    elif not enemy_on_ground:
        enemy_pose = "jump"
    elif (two_player and (p2_left_held or p2_right_held) and enemy_on_ground and not game_over) or (abs(enemy_x - player_x) > 60 and not game_over and not training and not two_player):
        enemy_pose = ["walk", "walk2", "walk3", "walk4", "walk5", "walk6", "walk7"][(ticks // 100) % 7]
    else:
        enemy_pose = ["idle", "idle2", "idle3", "idle4", "idle5", "idle6", "idle7"][((ticks // 160) + 3) % 7]
    enemy_img = get_2p_image(enemy_char,enemy_pose)
    enemy_moving = (not game_over and enemy_on_ground and not enemy_crouching and
                    ((two_player and (p2_left_held or p2_right_held or enemy_dash_timer > 0))
                     or (not training and not two_player and (abs(enemy_x - player_x) > 60 or enemy_retreat_timer > 0 or enemy_dash_timer > 0 or abs(enemy_vx) > 0.5))))
    if enemy_pose == "guard" and enemy_moving:
        enemy_img = get_guard_walk_image(enemy_char, ticks, enemy=True)
    if enemy_char == "blue_glasses" and enemy_stun == 0 and enemy_guard_timer == 0:
        if enemy_parry_timer > 0 and "parry" in shankh_skill_sprites:
            enemy_img = get_enemy_skill_image("parry")
        elif enemy_flag_timer > 0 and flag_pose_name(enemy_flag_timer) in shankh_skill_sprites:
            enemy_img = get_enemy_skill_image(flag_pose_name(enemy_flag_timer))
        elif ((cutin_timer > 0 and cutin_owner == "enemy") or enemy_super_timer > 95) and "mouth_curry" in shankh_skill_sprites:
            enemy_img = get_enemy_skill_image("mouth_curry")
        elif enemy_curry_fist_timer > 280 and "curry_fist" in shankh_skill_sprites:
            enemy_img = get_enemy_skill_image("curry_fist")
    if enemy_char == "white_tshirt" and enemy_guard_timer == 0:
        if mur_grab_state == "enemy":
            enemy_img = get_2p_image(enemy_char, "punch" if mur_pummel_timer > 0 else "step_punch")
        elif enemy_mur_sword_thrust_timer > 0 and arm_sword_pose_name(enemy_mur_sword_thrust_timer) in mur_skill_sprites:
            enemy_img = get_enemy_mur_skill_image(arm_sword_pose_name(enemy_mur_sword_thrust_timer))
        elif enemy_mur_grab_startup > 0 or enemy_mur_sword_thrust_timer > 0:
            enemy_img = get_2p_image(enemy_char, "step_punch")
    enemy_komai_pose = ""
    if enemy_char == "black_jacket":
        if enemy_komai_breathless_timer > 0:
            enemy_komai_pose = "breathless"
        elif enemy_komai_tackle_timer > 0:
            enemy_komai_pose = "shoulder_tackle" if (ticks // 110) % 2 == 0 else "shoulder_tackle2"
        elif enemy_komai_fire_timer > 0:
            enemy_komai_pose = "koma_fire"
        elif enemy_komai_cola_timer > 0:
            enemy_komai_pose = "cola"
        elif enemy_komai_counter_timer > 0:
            enemy_komai_pose = "counter"
        elif enemy_komai_charge_frames > 0:
            enemy_komai_pose = "charge" if (ticks // 100) % 2 == 0 else "charge2"
        elif enemy_komai_charge_release_timer > 0:
            enemy_komai_pose = "charge2"
        if enemy_komai_pose:
            if enemy_komai_pose in komai_skill_sprites:
                enemy_img = get_enemy_komai_skill_image(enemy_komai_pose)
            else:
                enemy_img = get_2p_image(enemy_char, {"breathless":"crouch","shoulder_tackle":"dash","shoulder_tackle2":"dash_mid","cola":"curry","counter":"guard","charge":"guard","charge2":"guard","koma_fire":"curry"}[enemy_komai_pose])
    enemy_gt_pose = ""
    if enemy_char == "beige_coat":
        if enemy_gt_drill_timer > 0:
            enemy_gt_pose = "drill"
        elif enemy_gt_drum_timer > 0:
            enemy_gt_pose = "drum"
        elif enemy_gt_dropkick_timer > 0:
            enemy_gt_pose = "dropkick"
        elif enemy_gt_clone_pose_timer > 0:
            enemy_gt_pose = "clone"
        if enemy_gt_pose:
            if enemy_gt_pose in gt_skill_sprites:
                enemy_img = get_enemy_gt_skill_image(enemy_gt_pose)
            else:
                enemy_img = get_2p_image(enemy_char, {"drill":"dash","drum":"curry","dropkick":"jump_kick","clone":"crouch"}[enemy_gt_pose])
    enemy_kmr_pose = ""
    if enemy_char == "long_coat":
        if enemy_kmr_barrage_timer > 0:
            enemy_kmr_pose = "barrage"
        elif enemy_kmr_lightning_timer > 14:
            enemy_kmr_pose = "lightning"
        elif enemy_kmr_counter_timer > 0:
            enemy_kmr_pose = "counter"
        if enemy_kmr_pose:
            if enemy_kmr_pose in kmr_skill_sprites:
                enemy_img = get_enemy_kmr_skill_image(enemy_kmr_pose)
            else:
                enemy_img = get_2p_image(enemy_char, {"lightning":"curry","barrage":"punch","counter":"guard"}[enemy_kmr_pose])
    enemy_yaju_pose = ""
    if enemy_char == "blue_suit":
        if enemy_yaju_transform_timer > 0:
            enemy_yaju_pose = "beast"
        elif enemy_yaju_ice_tea_timer > 0 and not enemy_yaju_beast:
            enemy_yaju_pose = "ice_tea"
        elif enemy_yaju_beast:
            enemy_yaju_pose = beast_pose_for(enemy_pose, ticks, enemy_attack_kind)
        if enemy_yaju_pose:
            if enemy_yaju_pose in yaju_skill_sprites:
                enemy_img = get_enemy_yaju_skill_image(enemy_yaju_pose)
            elif enemy_yaju_pose in ("beast", "beast_attack", "ice_tea"):
                enemy_img = get_2p_image(enemy_char, {"beast":"dash","beast_attack":"punch","ice_tea":"curry"}[enemy_yaju_pose])
            else:
                enemy_img = get_2p_image(enemy_char, beast_fallback_pose(enemy_yaju_pose))
                enemy_yaju_pose = ""
    enemy_katsuragi_pose = ""
    if enemy_char == "katana":
        if enemy_katsuragi_super_state == "charge":
            enemy_katsuragi_pose = "super_charge"
        elif enemy_katsuragi_super_state in ("dash1", "dash2"):
            enemy_katsuragi_pose = "super_dash"
        elif enemy_katsuragi_mikiri_timer > 0:
            enemy_katsuragi_pose = "mikiri"
        elif enemy_katsuragi_plant_timer > 0:
            enemy_katsuragi_pose = "plant_sword" if enemy_katsuragi_plant_pending == "plant" else "pickup_sword"
        elif enemy_katsuragi_barehand and enemy_pose not in ("ko", "hit", "hit_mid", "hit_heavy"):
            if enemy_pose == "guard":
                enemy_katsuragi_pose = "barehand_guard"
            elif enemy_pose.startswith("crouch"):
                enemy_katsuragi_pose = "barehand_crouch"
            elif enemy_attack_kind in KICK_KINDS + ("crouch_kick",) and (enemy_guard_timer == 0):
                enemy_katsuragi_pose = "barehand_kick"
            elif enemy_pose.startswith("punch_seq") or enemy_pose in ("heavy_punch", "step_punch", "uppercut", "air_punch"):
                enemy_katsuragi_pose = "barehand_punch"
            elif enemy_pose.startswith("walk"):
                enemy_katsuragi_pose = "barehand_walk"
            else:
                enemy_katsuragi_pose = "barehand_idle"
        if enemy_katsuragi_pose in katsuragi_skill_sprites:
            enemy_img = get_enemy_katsuragi_skill_image(enemy_katsuragi_pose)
        elif enemy_katsuragi_pose:
            enemy_katsuragi_pose = ""
    if enemy_char == "spear":
        if enemy_kbtit_super_timer > 0:
            _gp = ["goddess1", "goddess2", "goddess3", "goddess4"][min(3, (240 - enemy_kbtit_super_timer) // 60)]
            if _gp in kbtit_skill_sprites:
                enemy_img = get_enemy_kbtit_skill_image(_gp)
        elif enemy_kbtit_spin_timer > 0:
            _sp2 = ["spin1", "spin2", "spin3"][((150 - enemy_kbtit_spin_timer) // 3) % 3]
            if _sp2 in kbtit_skill_sprites:
                enemy_img = get_enemy_kbtit_skill_image(_sp2)
        elif enemy_attack_kind == "kbtit_throw":
            if "barehand_throw_follow" in kbtit_skill_sprites:
                enemy_img = get_enemy_kbtit_skill_image("barehand_throw_follow")
        elif enemy_kbtit_plant_timer > 0 or enemy_kbtit_barehand:
            _bp = kbtit_barehand_pose_name(enemy_pose, enemy_attack_kind,
                                           enemy_kbtit_plant_timer, enemy_kbtit_plant_pending)
            if black_flash_timer > 18 and black_flash_owner == "enemy":
                _bp = "barehand_black_flash"
            if _bp in kbtit_skill_sprites:
                enemy_img = get_enemy_kbtit_skill_image(_bp)
    if enemy_char == "gym" and enemy_hideshi_rage:
        _rp = {"idle":"rage_idle","guard":"rage_guard","crouch":"rage_crouch","crouch_mid":"rage_crouch",
               "jump":"rage_jump","dash":"rage_dash","dash_mid":"rage_dash","hit":"rage_hit","hit_mid":"rage_hit",
               "hit_heavy":"rage_hit_heavy","ko":"rage_ko","heavy_punch":"rage_heavy_punch",
               "heavy_kick":"rage_heavy_kick","uppercut":"rage_uppercut","step_punch":"rage_step_punch",
               "crouch_punch":"rage_crouch_punch","crouch_kick":"rage_crouch_kick","air_punch":"rage_jump",
               "jump_kick":"rage_jump"}.get(enemy_pose)
        if enemy_pose.startswith("walk"):
            _rp = "rage_walk"
        elif enemy_pose.startswith("idle"):
            _rp = "rage_idle" if (ticks // 200) % 2 == 0 else "rage_idle2"
        elif enemy_pose.startswith("punch_seq"):
            _rp = "rage_punch"
        elif enemy_pose.startswith("kick_seq"):
            _rp = "rage_kick"
        if enemy_hideshi_rage_timer > 0:
            _rp = "rage_transform"
        if _rp in hideshi_skill_sprites:
            enemy_img = get_enemy_hideshi_skill_image(_rp)
    if enemy_down_timer > 0 and enemy_on_ground and not game_over:
        if enemy_char == "blue_suit" and enemy_yaju_beast and "beast_ko" in yaju_skill_sprites:
            enemy_img = get_enemy_yaju_skill_image("beast_ko")
            enemy_yaju_pose = "beast_ko"
        elif enemy_char == "spear" and enemy_kbtit_barehand and "barehand_ko" in kbtit_skill_sprites:
            enemy_img = get_enemy_kbtit_skill_image("barehand_ko")
            enemy_yaju_pose = ""
        else:
            enemy_img = get_2p_image(enemy_char, "ko")
            enemy_yaju_pose = ""
        enemy_komai_pose = ""; enemy_gt_pose = ""; enemy_kmr_pose = ""; enemy_katsuragi_pose = ""
    if enemy_sleep_timer > 0:
        if enemy_char == "blue_suit" and enemy_yaju_beast and "beast_ko" in yaju_skill_sprites:
            enemy_img = get_enemy_yaju_skill_image("beast_ko")
            enemy_yaju_pose = "beast_ko"
        elif enemy_char == "spear" and enemy_kbtit_barehand and "barehand_ko" in kbtit_skill_sprites:
            enemy_img = get_enemy_kbtit_skill_image("barehand_ko")
            enemy_yaju_pose = ""
        else:
            enemy_img = get_2p_image(enemy_char, "ko")
            enemy_yaju_pose = ""
    enemy_draw_x = enemy_x - 52
    enemy_draw_y = enemy_y - 54
    enemy_flag_pose = enemy_char == "blue_glasses" and enemy_flag_timer > 0 and flag_pose_name(enemy_flag_timer) in shankh_skill_sprites
    enemy_arm_sword_pose = enemy_char == "white_tshirt" and enemy_mur_sword_thrust_timer > 0 and arm_sword_pose_name(enemy_mur_sword_thrust_timer) in mur_skill_sprites
    if enemy_komai_pose == "koma_fire" and enemy_komai_pose in komai_skill_sprites:
        enemy_img = pygame.transform.smoothscale(enemy_img, (240, 140))
        enemy_draw_x = enemy_x + 25 - (170 if enemy_x > player_x else 70)
        enemy_draw_y = enemy_y - 60
    elif enemy_komai_pose and enemy_komai_pose in komai_skill_sprites:
        _kw = max(1, int(enemy_img.get_width() * 125 / enemy_img.get_height()))
        enemy_img = pygame.transform.smoothscale(enemy_img, (_kw, 125))
        enemy_draw_x = enemy_x + 25 - _kw // 2
        enemy_draw_y = enemy_y - 45
        if enemy_komai_charge_frames > 0:
            _shake = 1 + int(3 * min(1.0, enemy_komai_charge_frames / KOMAI_CHARGE_MAX))
            enemy_draw_x += _shake if (ticks // 50) % 2 == 0 else -_shake
            enemy_draw_y += 2 if (ticks // 100) % 2 == 0 else -1
        elif enemy_komai_tackle_timer > 0:
            enemy_draw_y += -3 if (ticks // 110) % 2 == 0 else 2
    elif enemy_gt_pose and enemy_gt_pose in gt_skill_sprites:
        _gw = max(1, int(enemy_img.get_width() * 125 / enemy_img.get_height()))
        enemy_img = pygame.transform.smoothscale(enemy_img, (_gw, 125))
        enemy_draw_x = enemy_x + 25 - _gw // 2
        enemy_draw_y = enemy_y - 45
        if enemy_gt_pose == "drill":
            enemy_img = pygame.transform.rotate(enemy_img, (12 if (ticks // 45) % 2 == 0 else -12))
            enemy_draw_x = enemy_x + 25 - enemy_img.get_width() // 2
            enemy_draw_y = enemy_y + 18 - enemy_img.get_height() // 2
        elif enemy_gt_pose == "drum":
            enemy_draw_y += -3 if (ticks // 90) % 2 == 0 else 2
    elif enemy_kmr_pose and enemy_kmr_pose in kmr_skill_sprites:
        _kh = 158 if enemy_kmr_pose == "lightning" else 132
        _kw = max(1, int(enemy_img.get_width() * _kh / enemy_img.get_height()))
        enemy_img = pygame.transform.smoothscale(enemy_img, (_kw, _kh))
        enemy_draw_x = enemy_x + 25 - _kw // 2
        enemy_draw_y = enemy_y + 80 - _kh
        if enemy_kmr_pose == "barrage":
            enemy_draw_x += 3 if (ticks // 45) % 2 == 0 else -3
    elif enemy_yaju_pose and enemy_yaju_pose in yaju_skill_sprites:
        if enemy_yaju_pose in ("beast", "beast_attack", "ice_tea"):
            _yh = 152 if enemy_yaju_pose == "beast" else 142 if enemy_yaju_pose == "beast_attack" else 138
        else:
            _yh = max(36, int(enemy_img.get_height() * 152 / 300))
        _yw = max(1, int(enemy_img.get_width() * _yh / enemy_img.get_height()))
        if _yw > 195:
            _yh = max(30, int(_yh * 195 / _yw)); _yw = 195
        enemy_img = pygame.transform.smoothscale(enemy_img, (_yw, _yh))
        enemy_draw_x = enemy_x + 25 - _yw // 2
        enemy_draw_y = enemy_y + 80 - _yh
        if enemy_yaju_transform_timer > 0:
            enemy_draw_x += 3 if (ticks // 45) % 2 == 0 else -3
    elif enemy_flag_pose or enemy_arm_sword_pose:
        enemy_img = pygame.transform.smoothscale(enemy_img, (256, 224))
        enemy_draw_x = enemy_x - 75
        enemy_draw_y = enemy_y - 144
    elif enemy_crouching or enemy_pose.startswith("crouch"):
        # 縦だけ潰さず縦横比を保って等倍縮小。中心と足元(enemy_y+80)を通常時とそろえる
        enemy_img = pygame.transform.smoothscale(enemy_img, (110, 96))
        enemy_draw_x = enemy_x - 30
        enemy_draw_y = enemy_y - 16
    else:
        enemy_img = pygame.transform.smoothscale(enemy_img, (154, 134))
    if enemy_komai_pose.startswith("shoulder_tackle"):
        if enemy_komai_tackle_dir == -1:
            enemy_img = pygame.transform.flip(enemy_img,True,False)
    elif enemy_gt_pose == "drill":
        if enemy_gt_drill_dir == -1:
            enemy_img = pygame.transform.flip(enemy_img,True,False)
    elif enemy_gt_pose == "dropkick":
        if enemy_gt_dropkick_dir == -1:
            enemy_img = pygame.transform.flip(enemy_img,True,False)
    elif enemy_kmr_pose == "barrage":
        if enemy_kmr_barrage_dir == -1:
            enemy_img = pygame.transform.flip(enemy_img,True,False)
    elif enemy_katsuragi_super_state in ("charge", "dash1", "dash2"):
        if enemy_katsuragi_super_dir == -1:
            enemy_img = pygame.transform.flip(enemy_img,True,False)
    elif enemy_x > player_x:
        enemy_img = pygame.transform.flip(enemy_img,True,False)
    if in_windup and enemy_attack_kind == "dive_kick" and not enemy_on_ground and enemy_yaju_pose != "beast_dive_kick":
        enemy_img = pygame.transform.rotate(enemy_img, 28 * facing)
        enemy_draw_x = enemy_x - 62
        enemy_draw_y = enemy_y - 64
    if game_over and enemy_hp <= 0 and 0 < ko_timer <= 60:
        # 倒れる途中だけ回転させる。ko画像自体が寝ている姿なので、回し続けると逆さまに立ってしまう
        center = (enemy_x + 25, enemy_draw_y + 67 - ko_angle / 85 * 10)
        enemy_img = grade_character(pygame.transform.rotate(enemy_img, -ko_angle * facing))
        blit_character(enemy_img, enemy_img.get_rect(center=center).topleft)
    elif enemy_katsuragi_super_state != "wait":
        if enemy_gt_clone_charges > 0 and not enemy_gt_pose:
            for _off in (-58, 58)[:enemy_gt_clone_charges]:
                _ghost = enemy_img.copy()
                _ghost.set_alpha(85)
                screen.blit(_ghost, (enemy_draw_x + _off, enemy_draw_y))
        blit_character(grade_character(enemy_img),(enemy_draw_x + (shake_x if enemy_stun > 0 and enemy_guard_timer == 0 else 0),enemy_draw_y))
    if enemy_char == "spear" and enemy_kbtit_barehand and not game_over:
        draw_barehand_aura(enemy_x, enemy_y, -facing, enemy_attack_kind, ticks)
    if enemy_char == "spear" and enemy_kbtit_spin_timer > 0 and not game_over:
        draw_kbtit_spin_effect(enemy_x + 25, enemy_y + 18, enemy_kbtit_spin_timer, -facing)
    draw_invuln_indicator()
    if curry_active:
        if curry_owner_char == "spear":
            draw_spear_projectile(curry_x + 15, curry_y + 22, curry_direction)
        elif curry_owner_char == "katana":
            draw_slash_wave(curry_x + 15, curry_y + 22, curry_direction)
        else:
            draw_curry_burst(curry_x + 15, curry_y + 15, curry_direction)
    if enemy_curry_active:
        if enemy_curry_owner_char == "spear":
            draw_spear_projectile(enemy_curry_x + 15, enemy_curry_y + 22, enemy_curry_direction)
        elif enemy_curry_owner_char == "katana":
            draw_slash_wave(enemy_curry_x + 15, enemy_curry_y + 22, enemy_curry_direction, purple=True)
        else:
            draw_curry_burst(enemy_curry_x + 15, enemy_curry_y + 15, enemy_curry_direction, purple=True)  # P2は紫カレー
    # MUR固有スキル演出
    for ball in water_balls:
        if ball[3] == 0:
            draw_water_ball(ball[0], ball[1], 16, enemy=False)
    for ball in enemy_water_balls:
        if ball[3] == 0:
            draw_water_ball(ball[0], ball[1], 16, enemy=True)
    if mur_super_ball is not None:
        draw_water_ball(mur_super_ball[0], mur_super_ball[1], 58, enemy=mur_super_ball[3], giant=True)
    if mur_barrier_timer > 0:
        draw_mur_barrier(player_x, player_y, enemy=False)
    if enemy_mur_barrier_timer > 0:
        draw_mur_barrier(enemy_x, enemy_y, enemy=True)
    if mur_sword_thrust_timer > 0 and arm_sword_pose_name(mur_sword_thrust_timer) not in mur_skill_sprites:
        # 専用ポーズが無い時だけ、一振りの間だけ剣を描く（終われば消える）
        arm_x = player_x + 25 + facing * 30
        arm_y = player_y - 12
        draw_mur_sword(arm_x, arm_y, facing)
    if enemy_mur_sword_thrust_timer > 0 and arm_sword_pose_name(enemy_mur_sword_thrust_timer) not in mur_skill_sprites:
        arm_x = enemy_x + 25 - facing * 30
        arm_y = enemy_y - 12
        draw_mur_sword(arm_x, arm_y, -facing)
    if mur_grab_state:
        held_x, held_y = (enemy_x, enemy_y) if mur_grab_state == "player" else (player_x, player_y)
        spark = mur_skill_effects.get("grab_spark")
        if spark is not None and mur_pummel_timer > 0:
            spark_img = pygame.transform.smoothscale(spark, (90, 90))
            screen.blit(spark_img, (held_x - 20, held_y - 55))
        # 脱出ゲージ（満タンで脱出）
        bar_x = max(8, min(672, held_x - 35))
        pygame.draw.rect(screen, (15,15,25), (bar_x, held_y - 78, 120, 14))
        pygame.draw.rect(screen, (255,90,60), (bar_x + 2, held_y - 76, int(116 * min(1.0, mur_grab_escape / 100)), 10))
        pygame.draw.rect(screen, (240,240,240), (bar_x, held_y - 78, 120, 14), 2)
        grab_label = ("P1キー連打で脱出！ P2: ;攻撃 :投げ" if two_player else "キー連打で脱出！") if mur_grab_state == "enemy" else ("F:つかみ攻撃 G:投げ P2キー連打で脱出" if two_player else "J:つかみ攻撃 K:投げ")
        gl = small_font.render(grab_label, True, (255,235,180))
        screen.blit(gl, (bar_x + (120 - gl.get_width()) // 2, held_y - 104))
    if player_char == "white_tshirt" and mur_barrier_timer > 0:
        bt = small_font.render(f"バリア {mur_barrier_timer / 60:.1f}s", True, (140,220,255))
        screen.blit(bt, (92, 94))
    if enemy_char == "white_tshirt" and enemy_mur_barrier_timer > 0:
        bt = small_font.render(f"P2バリア {enemy_mur_barrier_timer / 60:.1f}s", True, (190,170,255))
        screen.blit(bt, (708 - bt.get_width(), 94))
    # KOMAI固有スキル演出
    if player_char == "black_jacket":
        if komai_armor_timer > 0:
            pulse = 4 * abs(((ticks // 100) % 2) - 0.5) * 2
            pygame.draw.ellipse(screen, (190, 220, 255), (player_x - 38 - pulse, player_y - 72 - pulse, 126 + pulse * 2, 158 + pulse * 2), 5)
            pygame.draw.ellipse(screen, (90, 140, 220), (player_x - 30, player_y - 64, 110, 142), 3)
            at = small_font.render(f"アーマー {komai_armor_timer / 60:.1f}s", True, (170, 215, 255))
            screen.blit(at, (92, 116))
        if komai_speed_timer > 0:
            for i in range(4):
                ly = player_y - 30 + i * 26
                pygame.draw.line(screen, (255, 240, 160), (player_x - 55 - facing * 30, ly), (player_x - 55 + facing * 10, ly), 3)
            st2 = small_font.render(f"高速化 {komai_speed_timer / 60:.1f}s", True, (255, 235, 150))
            screen.blit(st2, (92, 138 if komai_armor_timer > 0 else 116))
        if komai_charge_frames > 0:
            ratio = komai_charge_frames / KOMAI_CHARGE_MAX
            glow_r = int(34 + ratio * 46 + 4 * abs(((ticks // 60) % 2) - 0.5) * 2)
            glow = pygame.Surface((glow_r * 2, glow_r * 2), pygame.SRCALPHA)
            pygame.draw.circle(glow, (255, 130, 20, 70), (glow_r, glow_r), glow_r)
            pygame.draw.circle(glow, (255, 200, 80, 110), (glow_r, glow_r), int(glow_r * 0.62))
            screen.blit(glow, (player_x + 25 - glow_r, player_y + 5 - glow_r))
            pygame.draw.rect(screen, (15,15,25), (player_x - 35, player_y - 92, 120, 14))
            pygame.draw.rect(screen, (255,140,30), (player_x - 33, player_y - 90, int(116 * ratio), 10))
            pygame.draw.rect(screen, (240,240,240), (player_x - 35, player_y - 92, 120, 14), 2)
            ct = small_font.render("CHARGE", True, (255,220,160))
            screen.blit(ct, (player_x + 25 - ct.get_width() // 2, player_y - 118))
        if komai_counter_timer > 0:
            pygame.draw.arc(screen, (120, 230, 255), (player_x - 5, player_y - 45, 85, 115), -1.2, 1.2, 6)
        if komai_tackle_timer > 0:
            for i in range(5):
                dx = player_x + 25 - komai_tackle_dir * (45 + i * 22)
                pygame.draw.circle(screen, (220, 200, 170), (int(dx), 372 - (i % 3) * 7), 7 - i)
    if enemy_char == "black_jacket":
        if enemy_komai_armor_timer > 0:
            pulse = 4 * abs(((ticks // 100) % 2) - 0.5) * 2
            pygame.draw.ellipse(screen, (190, 220, 255), (enemy_x - 38 - pulse, enemy_y - 72 - pulse, 126 + pulse * 2, 158 + pulse * 2), 5)
            at = small_font.render(f"P2アーマー {enemy_komai_armor_timer / 60:.1f}s", True, (170, 215, 255))
            screen.blit(at, (708 - at.get_width(), 116))
        if enemy_komai_speed_timer > 0:
            st2 = small_font.render(f"P2高速化 {enemy_komai_speed_timer / 60:.1f}s", True, (255, 235, 150))
            screen.blit(st2, (708 - st2.get_width(), 138 if enemy_komai_armor_timer > 0 else 116))
        if enemy_komai_charge_frames > 0:
            ratio = min(1.0, enemy_komai_charge_frames / KOMAI_CHARGE_MAX)
            glow_r = int(34 + ratio * 46)
            glow = pygame.Surface((glow_r * 2, glow_r * 2), pygame.SRCALPHA)
            pygame.draw.circle(glow, (255, 130, 20, 70), (glow_r, glow_r), glow_r)
            pygame.draw.circle(glow, (255, 200, 80, 110), (glow_r, glow_r), int(glow_r * 0.62))
            screen.blit(glow, (enemy_x + 25 - glow_r, enemy_y + 5 - glow_r))
            pygame.draw.rect(screen, (15,15,25), (enemy_x - 35, enemy_y - 92, 120, 14))
            pygame.draw.rect(screen, (255,140,30), (enemy_x - 33, enemy_y - 90, int(116 * ratio), 10))
            pygame.draw.rect(screen, (240,240,240), (enemy_x - 35, enemy_y - 92, 120, 14), 2)
        if enemy_komai_counter_timer > 0:
            pygame.draw.arc(screen, (120, 230, 255), (enemy_x - 30, enemy_y - 45, 85, 115), 1.9, 4.4, 6)
        if enemy_komai_tackle_timer > 0:
            for i in range(5):
                dx = enemy_x + 25 - enemy_komai_tackle_dir * (45 + i * 22)
                pygame.draw.circle(screen, (220, 200, 170), (int(dx), 372 - (i % 3) * 7), 7 - i)
    # GT影分身の煙（無効化した場所と湧いた場所に出る）
    for _smoke in gt_smoke:
        _p = 1 - _smoke[2] / _smoke[3]
        _alpha = int(190 * (1 - _p))
        for _i, (_dx, _dy, _r) in enumerate(((-34, 18, 26), (0, -6, 34), (34, 18, 26), (-16, -30, 22), (18, -28, 24))):
            _rr = max(2, int(_r * (0.55 + _p * 0.9)))
            _surf = pygame.Surface((_rr * 2, _rr * 2), pygame.SRCALPHA)
            pygame.draw.circle(_surf, (245, 248, 252, _alpha), (_rr, _rr), _rr)
            pygame.draw.circle(_surf, (212, 220, 235, _alpha), (_rr, _rr), max(2, int(_rr * 0.65)))
            screen.blit(_surf, (_smoke[0] + _dx - _rr, _smoke[1] + _dy - _rr - int(_p * 18)))
    if player_char == "spear" and kbtit_barehand:
        bt = small_font.render("素手中（槍の近くで" + ("Y" if two_player else "O") + "で拾う／黒閃3%）", True, (255, 220, 150))
        screen.blit(bt, (92, 116))
    if enemy_char == "spear" and enemy_kbtit_barehand:
        bt = small_font.render("P2素手中（槍の近くで@で拾う／黒閃3%）" if two_player else "P2素手中（黒閃3%）", True, (255, 220, 150))
        screen.blit(bt, (708 - bt.get_width(), 116))
    if black_flash_timer > 0:
        # 黒閃: 黒い雷（紫の発光＋黒芯）＋大きな文字。描画で乱数を使わない（オンライン同期を乱さない）
        import math as _math
        _t = black_flash_timer
        _dark = pygame.Surface((800, 450), pygame.SRCALPHA)
        _dark.fill((10, 0, 25, min(150, _t * 6)))
        screen.blit(_dark, (0, 0))
        for _i in range(9):
            _ang = _i * 0.7 + _t * 0.35
            _pts = [(black_flash_x, black_flash_y)]
            for _seg in range(1, 5):
                _r = _seg * 34
                _off = _math.sin(_t * 1.7 + _i * 2.3 + _seg * 1.9) * 22
                _pts.append((black_flash_x + _math.cos(_ang) * _r + _off,
                             black_flash_y + _math.sin(_ang) * _r * 0.75 + _off * 0.5))
            pygame.draw.lines(screen, (150, 60, 255), False, _pts, 9)
            pygame.draw.lines(screen, (5, 0, 15), False, _pts, 5)
            pygame.draw.lines(screen, (230, 200, 255), False, _pts, 2)
        pygame.draw.circle(screen, (20, 0, 40), (black_flash_x, black_flash_y), 34)
        pygame.draw.circle(screen, (170, 80, 255), (black_flash_x, black_flash_y), 34, 4)
        _bf_text = glow_text("黒閃", move_title_font, (200, 140, 255))
        screen.blit(_bf_text, (black_flash_x - _bf_text.get_width() // 2, max(70, black_flash_y - 150)))
        black_flash_timer = black_flash_timer - 1
    if player_char == "katana" and katsuragi_barehand:
        bt = small_font.render("素手中（刀の近くで" + ("T" if two_player else "I") + "で拾う）", True, (255, 220, 150))
        screen.blit(bt, (92, 116))
    if enemy_char == "katana" and enemy_katsuragi_barehand:
        bt = small_font.render("P2素手中（刀の近くでPで拾う）" if two_player else "P2素手中", True, (255, 220, 150))
        screen.blit(bt, (708 - bt.get_width(), 116))
    for _charge, _cx, _cy in ((katsuragi_super_charge if katsuragi_super_state == "charge" else 0, player_x, player_y),
                              (enemy_katsuragi_super_charge if enemy_katsuragi_super_state == "charge" else 0, enemy_x, enemy_y)):
        if _charge > 0:
            _ratio = _charge / 90
            pygame.draw.rect(screen, (15, 15, 25), (_cx - 35, _cy - 92, 120, 14))
            pygame.draw.rect(screen, (120, 220, 255), (_cx - 33, _cy - 90, int(116 * _ratio), 10))
            pygame.draw.rect(screen, (240, 240, 240), (_cx - 35, _cy - 92, 120, 14), 2)
            _ct = small_font.render("CHARGE", True, (190, 235, 255))
            screen.blit(_ct, (_cx + 25 - _ct.get_width() // 2, _cy - 118))
    if player_char == "beige_coat" and gt_clone_charges > 0:
        bt = small_font.render(f"影分身 残り{gt_clone_charges}回", True, (170, 225, 255))
        screen.blit(bt, (92, 116))
    if enemy_char == "beige_coat" and enemy_gt_clone_charges > 0:
        bt = small_font.render(f"P2影分身 残り{enemy_gt_clone_charges}回", True, (170, 225, 255))
        screen.blit(bt, (708 - bt.get_width(), 116))
    # KMR稲妻演出（黒雲→落雷。落雷の瞬間は画面が光る）
    for _lt, _lx in ((kmr_lightning_timer, kmr_lightning_x), (enemy_kmr_lightning_timer, enemy_kmr_lightning_x)):
        if _lt > 14:
            draw_lightning_cloud(_lx, 128, True)
        elif _lt > 0:
            draw_lightning_cloud(_lx, 128, False)
            draw_lightning_bolt(_lx, 144, 382)
            if _lt >= 11:
                _flash = pygame.Surface((800, 450), pygame.SRCALPHA)
                _flash.fill((210, 235, 255, (_lt - 10) * 26))
                screen.blit(_flash, (0, 0))
    # KMRカウンター構えの弧
    if player_char == "long_coat" and kmr_counter_timer > 0:
        pygame.draw.arc(screen, (255, 220, 90), (player_x - 8, player_y - 48, 92, 122), -1.2, 1.2, 6)
    if enemy_char == "long_coat" and enemy_kmr_counter_timer > 0:
        pygame.draw.arc(screen, (255, 220, 90), (enemy_x - 34, enemy_y - 48, 92, 122), 1.9, 4.4, 6)
    # YAJU固有スキル演出（ビースト化のオーラ・爆発・睡眠のZzz）
    if player_char == "blue_suit" and yaju_beast:
        pulse = 4 * abs(((ticks // 90) % 2) - 0.5) * 2
        if yaju_transform_timer == 0:
            pygame.draw.ellipse(screen, (255, 90, 30), (player_x - 42 - pulse, player_y - 78 - pulse, 134 + pulse * 2, 164 + pulse * 2), 3)
        bt = small_font.render("ビースト化中 攻撃力2倍", True, (255, 150, 90))
        screen.blit(bt, (92, 94))
    if enemy_char == "blue_suit" and enemy_yaju_beast:
        pulse = 4 * abs(((ticks // 90) % 2) - 0.5) * 2
        if enemy_yaju_transform_timer == 0:
            pygame.draw.ellipse(screen, (255, 90, 30), (enemy_x - 42 - pulse, enemy_y - 78 - pulse, 134 + pulse * 2, 164 + pulse * 2), 3)
        bt = small_font.render("P2ビースト化中 攻撃力2倍", True, (255, 150, 90))
        screen.blit(bt, (708 - bt.get_width(), 94))
    for _boom in yaju_explosions[:]:
        _boom[2] = _boom[2] - 1
        if _boom[2] <= 0:
            yaju_explosions.remove(_boom)
            continue
        _p = 1 - _boom[2] / 30
        _r = int(30 + _p * 165)
        _surf = pygame.Surface((_r * 2, _r * 2), pygame.SRCALPHA)
        pygame.draw.circle(_surf, (255, 110, 20, int(150 * (1 - _p))), (_r, _r), _r)
        pygame.draw.circle(_surf, (255, 210, 90, int(190 * (1 - _p))), (_r, _r), max(2, int(_r * 0.62)))
        pygame.draw.circle(_surf, (255, 255, 235, int(220 * (1 - _p))), (_r, _r), max(2, int(_r * 0.34)))
        screen.blit(_surf, (_boom[0] - _r, _boom[1] - _r))
    for _sleep, _sx, _sy in ((player_sleep_timer, player_x, player_y), (enemy_sleep_timer, enemy_x, enemy_y)):
        if _sleep > 0:
            _bob = (ticks // 160) % 3
            zt = font.render("Z z z", True, (170, 220, 255))
            screen.blit(zt, (_sx + 25 - zt.get_width() // 2, _sy - 118 - _bob * 5))
            st3 = small_font.render(f"睡眠 {_sleep / 60:.1f}s", True, (170, 220, 255))
            screen.blit(st3, (_sx + 25 - st3.get_width() // 2, _sy - 82))
    # Shankh固有スキル演出
    if player_char == "blue_glasses":
        if curry_fist_timer > 0:
            aura = shankh_skill_effects.get("curry_fist_aura")
            if aura is not None:
                aura_img = pygame.transform.smoothscale(aura, (175, 195))
                aura_img.set_alpha(95 + int(45 * abs(((ticks // 90) % 2) - 0.5) * 2))
                screen.blit(aura_img, (player_x - 62, player_y - 88))
            else:
                pygame.draw.ellipse(screen, (255, 130, 0), (player_x - 35, player_y - 70, 120, 160), 5)
            buff_text = small_font.render(f"カレー拳 {curry_fist_timer / 60:.1f}s", True, (255, 190, 60))
            screen.blit(buff_text, (92, 94))
        if shankh_parry_timer > 0 or parry_success_timer > 0:
            arc = shankh_skill_effects.get("parry_effect")
            if arc is not None:
                arc_img = pygame.transform.smoothscale(arc, (120, 120))
                if facing == -1:
                    arc_img = pygame.transform.flip(arc_img, True, False)
                screen.blit(arc_img, (player_x + (25 if facing == 1 else -95), player_y - 45))
            else:
                pygame.draw.arc(screen, (120, 230, 255), (player_x - 10, player_y - 40, 80, 110), -1.2, 1.2, 6)
        if flag_timer > 0 and flag_pose_name(flag_timer) not in shankh_skill_sprites:
            # 画像が無い場合のみ従来の旗エフェクトで代用
            progress = 1 - flag_timer / 42
            angle = -55 + progress * 115 if progress < 0.55 else 60 - (progress - 0.55) * 45
            draw_indian_flag(player_x + 25 + facing * (55 + progress * 35), player_y - 45 + progress * 35, angle, 1.0)
    for drop in curry_rain:
        draw_curry_burst(drop[0], drop[1], 1)
    for drop in enemy_curry_rain:
        draw_curry_burst(drop[0], drop[1], 1, purple=True)  # P2の超必殺も紫カレー
    # 超必殺ゲージは下部SPECIALゲージに表示
    if training and skill_text_timer > 0 and skill_text:
        # 技名表示（チャージアタック等）はトレーニングモードだけ。通常試合では出さない
        st = font.render(skill_text, True, (255, 220, 80))
        shadow = font.render(skill_text, True, (80, 30, 0))
        screen.blit(shadow, ((800 - st.get_width()) // 2 + 3, 168))
        screen.blit(st, ((800 - st.get_width()) // 2, 165))
    if enemy_char == "blue_glasses":
        if enemy_curry_fist_timer > 0:
            aura = shankh_skill_effects.get("curry_fist_aura")
            if aura is not None:
                aura_img = pygame.transform.smoothscale(aura, (175, 195))
                aura_img.set_alpha(95 + int(45 * abs(((ticks // 90) % 2) - 0.5) * 2))
                screen.blit(aura_img, (enemy_x - 62, enemy_y - 88))
            else:
                pygame.draw.ellipse(screen, (255, 130, 0), (enemy_x - 35, enemy_y - 70, 120, 160), 5)
            buff_text = small_font.render(f"P2カレー拳 {enemy_curry_fist_timer / 60:.1f}s", True, (255, 190, 60))
            screen.blit(buff_text, (708 - buff_text.get_width(), 94))
        if enemy_flag_timer > 0 and flag_pose_name(enemy_flag_timer) not in shankh_skill_sprites:
            progress = 1 - enemy_flag_timer / 42
            angle = -55 + progress * 115 if progress < 0.55 else 60 - (progress - 0.55) * 45
            draw_indian_flag(enemy_x + 25 - facing * (55 + progress * 35), enemy_y - 45 + progress * 35, angle, 1.0, -facing)
    # コンボ表示: トレーニングだけでなく試合中も出す（2発以上）。P1は左、2P VSのP2は右。
    # HUD帯（〜96）と疲労/捌きゲージ（100〜113）の下に置いて重ならないようにする。
    if combo_count >= 2:
        combo_text = stage_font.render(f"{combo_count} COMBO", True, (255, 230, 80))
        combo_shadow = stage_font.render(f"{combo_count} COMBO", True, (60, 30, 0))
        screen.blit(combo_shadow, (27, 119))
        screen.blit(combo_text, (24, 116))
        combo_dmg_text = small_font.render(f"{int(combo_damage)} DAMAGE", True, (255, 255, 255))
        combo_dmg_shadow = small_font.render(f"{int(combo_damage)} DAMAGE", True, (0, 0, 0))
        screen.blit(combo_dmg_shadow, (27, 157))
        screen.blit(combo_dmg_text, (24, 154))
        _cname = small_font.render(combo_profile(player_char, yaju_beast)["name"], True, (170, 225, 255))
        screen.blit(_cname, (24, 176))
        if p1_route["connection"]:
            _conn = small_font.render(p1_route["connection"], True, (255, 205, 90))
            screen.blit(_conn, (24, 202))
    if two_player and p2_combo_count >= 2:
        combo_text = stage_font.render(f"{p2_combo_count} COMBO", True, (255, 170, 190))
        combo_shadow = stage_font.render(f"{p2_combo_count} COMBO", True, (60, 0, 20))
        screen.blit(combo_shadow, (779 - combo_text.get_width(), 119))
        screen.blit(combo_text, (776 - combo_text.get_width(), 116))
        combo_dmg_text = small_font.render(f"{int(p2_combo_damage)} DAMAGE", True, (255, 255, 255))
        combo_dmg_shadow = small_font.render(f"{int(p2_combo_damage)} DAMAGE", True, (0, 0, 0))
        screen.blit(combo_dmg_shadow, (779 - combo_dmg_text.get_width(), 157))
        screen.blit(combo_dmg_text, (776 - combo_dmg_text.get_width(), 154))
        _cname2 = small_font.render(combo_profile(enemy_char, enemy_yaju_beast)["name"], True, (255, 190, 210))
        screen.blit(_cname2, (776 - _cname2.get_width(), 176))
        if p2_route["connection"]:
            _conn2 = small_font.render(p2_route["connection"], True, (255, 205, 90))
            screen.blit(_conn2, (776 - _conn2.get_width(), 202))
    if training:
        # ダメージ数字は練習場だけ表示（浮き上がって消える）
        for popup in damage_popups[:]:
            popup[2] = popup[2] - 0.7
            popup[3] = popup[3] - 1
            if popup[3] <= 0:
                damage_popups.remove(popup)
                continue
            dmg_text = font.render(str(popup[0]), True, (255, 230, 80))
            dmg_text.set_alpha(max(0, min(255, popup[3] * 5)))
            screen.blit(dmg_text, (popup[1] - dmg_text.get_width() // 2, popup[2]))
    else:
        damage_popups.clear()
    # 飛び道具相殺エフェクト（閃光＋火花。約20〜30フレームで消える）
    for flash in clash_flashes[:]:
        flash[2] = flash[2] - 1
        if flash[2] <= 0:
            clash_flashes.remove(flash)
            continue
        r = int(62 * (1 - flash[2] / 12) + 12)
        flash_surf = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
        pygame.draw.circle(flash_surf, (255, 200, 80, int(170 * flash[2] / 12)), (r, r), r)
        pygame.draw.circle(flash_surf, (255, 255, 230, int(220 * flash[2] / 12)), (r, r), max(2, r // 2))
        screen.blit(flash_surf, (flash[0] - r, flash[1] - r))
    for particle in clash_particles[:]:
        particle[0] = particle[0] + particle[2]
        particle[1] = particle[1] + particle[3]
        particle[3] = particle[3] + 0.28
        particle[2] = particle[2] * 0.96
        particle[4] = particle[4] - 1
        if particle[4] <= 0:
            clash_particles.remove(particle)
            continue
        alpha = int(255 * particle[4] / particle[5])
        p_surf = pygame.Surface((particle[6] * 2, particle[6] * 2), pygame.SRCALPHA)
        pygame.draw.circle(p_surf, particle[7] + (alpha,), (particle[6], particle[6]), particle[6])
        screen.blit(p_surf, (particle[0] - particle[6], particle[1] - particle[6]))
        pygame.draw.line(screen, particle[7], (particle[0], particle[1]),
                         (particle[0] - particle[2] * 2.2, particle[1] - particle[3] * 2.2), 2)
    # GAKI超必殺: ロケットランチャー＆マシンガンと弾
    if gaki_super_timer > 0 or gaki_rockets or gaki_bullets:
        _op = gaki_super_owner == "player"
        _ox, _oy = (player_x, player_y) if _op else (enemy_x, enemy_y)
        _tx = enemy_x if _op else player_x
        _dir = 1 if _tx >= _ox else -1
        if gaki_super_timer > 0:
            # 肩のロケットランチャー
            _rx, _ry = _ox + 25, _oy - 28
            pygame.draw.polygon(screen, (70, 90, 60), [(_rx - _dir * 34, _ry - 11), (_rx + _dir * 52, _ry - 13),
                                                        (_rx + _dir * 52, _ry + 9), (_rx - _dir * 34, _ry + 11)])
            pygame.draw.rect(screen, (35, 45, 32), (_rx + _dir * 44 - 5, _ry - 15, 10, 28))
            pygame.draw.rect(screen, (150, 160, 140), (_rx - _dir * 10 - 4, _ry - 16, 8, 8))
            # 手のマシンガン
            _mx, _my = _ox + 25 + _dir * 18, _oy + 20
            pygame.draw.rect(screen, (30, 32, 38), (min(_mx, _mx + _dir * 58), _my - 6, 58, 12))
            pygame.draw.rect(screen, (55, 58, 66), (_mx + _dir * 34 - 3, _my + 4, 7, 18))
            pygame.draw.rect(screen, (90, 95, 105), (_mx + _dir * 52 - 3, _my - 4, 8, 8))
            if gaki_super_timer % 4 in (0, 1):
                _fx = _mx + _dir * 66
                pygame.draw.polygon(screen, (255, 220, 90), [(_fx, _my), (_fx + _dir * 24, _my - 8), (_fx + _dir * 13, _my), (_fx + _dir * 24, _my + 8)])
        for _b in gaki_bullets:
            pygame.draw.line(screen, (255, 235, 140), (_b[0] - _b[2] * 1.4, _b[1] - _b[3] * 1.4), (_b[0], _b[1]), 3)
            pygame.draw.circle(screen, (255, 255, 220), (int(_b[0]), int(_b[1])), 2)
        for _r in gaki_rockets:
            _rd = 1 if _r[2] >= 0 else -1
            pygame.draw.polygon(screen, (200, 70, 45), [(_r[0] + _rd * 18, _r[1]), (_r[0] - _rd * 6, _r[1] - 7), (_r[0] - _rd * 6, _r[1] + 7)])
            pygame.draw.rect(screen, (90, 100, 80), (min(_r[0] - _rd * 22, _r[0] - _rd * 6), _r[1] - 6, 16, 12))
            pygame.draw.polygon(screen, (255, 170, 50), [(_r[0] - _rd * 22, _r[1]), (_r[0] - _rd * 38, _r[1] - 6), (_r[0] - _rd * 38, _r[1] + 6)])
    if show_hitboxes:
        draw_hitbox_overlay()
    draw_battle_hud()
    if training:
        # コンボ案内はトレーニングモードだけ（通常試合・2P VS・オンラインでは出さない）
        draw_combo_guidance_training(player_char, p1_route, beast=yaju_beast,
                                     barehand=(katsuragi_barehand or kbtit_barehand), slow=player_slow_timer > 0)
        # 技の説明・操作ヘルプはトレーニングモードでのみ表示
        help_bg = pygame.Surface((780, 52), pygame.SRCALPHA)
        help_bg.fill((0, 0, 0, 150))
        screen.blit(help_bg, (10, 392))
        help1 = small_font.render("P1 A/D移動 Wジャンプ Xしゃがみ Sガード J弱P K弱K Shift+J/K強 L飛び道具 U/I/O必殺 SPACE超必殺 H:技説明 F3:判定表示", True, (255, 255, 190))
        blit_centered_fit(help1, 394)
        if player_char == "black_jacket":
            help2_text = "KOMAI: L長押しチャージ Uカウンター Iコーラ Oアーマー付与 Mコマファイアー SPACEタックル"
        elif player_char == "white_tshirt":
            help2_text = "MUR: ゲージ増加0.65倍 L便乗バースト(水玉2連) Uつかみ(J攻撃/K投げ) Iぶち込んでやるぜ Oおっそうだな SPACE嘘つけ絶対見てたゾ！"
        elif player_char == "beige_coat":
            help2_text = "GT: 超高速・低火力(相手怯みなし) ゲージ20秒で自動MAX+当てても0.85倍で増加 Uドリル Iドラム Oドロップキック SPACE影分身"
        elif player_char == "long_coat":
            help2_text = "KMR: 攻撃力高め・HP280 Lカレー U稲妻 Iカウンター(1/4) SPACEなめてんじゃねーぞ(ゲージ1/5から可・溜めた分だけ連打)"
        elif player_char == "blue_suit":
            help2_text = "YAJU: ゲージ増加0.65倍 Lカレー 必殺なし Uビースト(超必殺/HP6割・攻撃2倍・爆発・戻れない) Iアイスティー(超必殺/相手5秒睡眠/ビースト中不可)"
        elif player_char == "gray_hoodie":
            help2_text = "GAKInoShankh: 攻撃力0・HP100 相手の攻撃開始から8F以内に同じボタン(J/K/L/U/I/O/M/SPACE)で捌き=ダメージ0＆背後へ カレー相殺も成功 10回で自動超必殺"
        elif player_char == "katana":
            help2_text = "Katsuragi葛城: 刀で射程長め L斬撃波 ガードで飛び道具跳ね返し U見切り(1/5・相手1秒スタン) I素手(1/3・速くて高火力1.3倍だが射程短い/刀の近くでI拾う) SPACE超必殺(長押しチャージ→壁ダッシュ往復)"
        elif player_char == "spear":
            help2_text = "kbtit: 槍で射程最長・攻撃頻度低め 弱攻撃は弱い(4/5) 強攻撃は強い(38/44)+スタン L突き波 U槍投げ(1/3・投げたら素手) I槍大回転(1/2) O槍を刺して素手/近くで拾う 素手は速く射程短い・通常技3%で黒閃(最大HP75%固定) SPACE女神超必殺"
        elif player_char == "gym":
            help2_text = "ひでし: HP320 白体操服 怒り前は高耐久・低火力 Lカレー Uやめちくりバスター(ゲージ70%・必中38) HP半分で怒りモード=上裸・腕4本刀4本・高火力・低耐久・必殺技とカレー消滅"
        elif player_char == "blue_glasses":
            help2_text = "Shankh: ゲージ増加0.9倍 ステップ後 前+J/K踏み込み 空中J/K空中技 空中X+K急降下 Lカレー Uパリイ Iフラッグ Oカレー拳 SPACE超必殺"
        else:
            help2_text = "ステップ後 前+J/K踏み込み 空中J/K空中技 空中X+K急降下 空中W+X垂直落下 Lカレーバースト"
        help2 = small_font.render(help2_text, True, (255, 210, 120))
        blit_centered_fit(help2, 418)
    draw_super_cutin()
    # announcements
    if intro_timer > 0:
        intro_timer = intro_timer - 1
        announce_text = (f"ARCADE {arcade_streak + 1}人目" if arcade else f"ROUND {player_wins + enemy_wins + 1}") if intro_timer > 45 else "FIGHT!"
        announce_timer = max(announce_timer, 2)
    if game_over and not training:
        if arcade and arcade_clear and player_wins >= 1:
            announce_text = "ARCADE CLEAR!"
        elif arcade and arcade_gameover:
            announce_text = "GAME OVER"
        elif player_wins >= wins_needed():
            announce_text = "P1 WIN!"
        elif enemy_wins >= wins_needed():
            announce_text = "P2 WIN!"
        elif time_up:
            announce_text = "TIME UP!"
        else:
            announce_text = "K.O.!"
        announce_timer = max(announce_timer, 2)
    if announce_timer > 0:
        announce_timer = announce_timer - 1
        big = announce_surface(announce_text)
        screen.blit(big, ((800-big.get_width())//2, 180-big.get_height()//2))
    if game_over and not training:
        # メニューは出さず、最小限の案内だけ。自動で次へ進む
        if arcade and (player_wins >= 1 or enemy_wins >= 1):
            guide = "" if match_end_input_locked() else (f"全{len(characters)-1}人制覇！{arcade_streak}連勝  N / CLICK: もう一度    Esc: MENU" if arcade_clear else f"GAME OVER {arcade_streak}連勝  N / CLICK: 最初から    Esc: MENU" if arcade_gameover else f"{arcade_streak}連勝中！  N / CLICK: 次の相手へ    Esc: MENU")
        else:
            guide = "" if match_end_input_locked() else (("PRESS N / CLICK: NEXT BATTLE    Esc: 切断" if online else "PRESS N / CLICK: NEXT BATTLE    Esc: MENU") if (player_wins >= wins_needed() or enemy_wins >= wins_needed()) else ("NEXT ROUND...   (J / CLICK: SKIP)" if online else "NEXT ROUND...   (F / ; / CLICK: SKIP)" if two_player else "NEXT ROUND...   (J / CLICK: SKIP)"))
        if guide:
            g = small_font.render(guide,True,(255,255,180))
            screen.blit(g,((800-g.get_width())//2,394))
    if online and online_desync:
        _dt = small_font.render("同期ずれ検出（回線かバージョン違いかも）", True, (255, 90, 90))
        screen.blit(_dt, ((800 - _dt.get_width()) // 2, 120))
    present_frame()
    clock.tick(60)
pygame.quit()
