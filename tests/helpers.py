"""Imagens sinteticas para os testes (nada depende de rede nem do Gemini)."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw


def make_character(scale: int = 1, color=(190, 40, 40)) -> Image.Image:
    """
    Personagem 40x64 (x scale) sobre fundo transparente, com:
      - um "olho" branco de 2x2 dentro da cabeca (branco DO personagem);
      - um braco em arco que deixa um vao fechado de ~10x14 px (vao de fundo).
    """
    img = Image.new("RGBA", (40, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle([12, 0, 27, 15], fill=color + (255,))              # cabeca
    d.rectangle([20, 5, 21, 6], fill=(255, 255, 255, 255))         # olho branco
    d.rectangle([12, 16, 27, 45], fill=(60, 60, 140, 255))         # tronco
    d.rectangle([28, 16, 39, 19], fill=(60, 60, 140, 255))         # braco: cima
    d.rectangle([36, 16, 39, 35], fill=(60, 60, 140, 255))         # braco: lado
    d.rectangle([28, 32, 39, 35], fill=(60, 60, 140, 255))         # braco: baixo
    d.rectangle([12, 46, 18, 63], fill=(40, 40, 40, 255))          # perna esq.
    d.rectangle([21, 46, 27, 63], fill=(40, 40, 40, 255))          # perna dir.
    if scale > 1:
        img = img.resize((40 * scale, 64 * scale), Image.Resampling.NEAREST)
    return img


def on_background(sprite: Image.Image, bg=(255, 255, 255), size=(256, 256), pos=None) -> Image.Image:
    tela = Image.new("RGBA", size, bg + (255,))
    if pos is None:
        pos = ((size[0] - sprite.width) // 2, (size[1] - sprite.height) // 2)
    tela.alpha_composite(sprite, pos)
    return tela.convert("RGB")


def magenta_sheet(n: int = 3) -> Image.Image:
    """Folha estilo rip de RO: N personagens lado a lado sobre magenta."""
    char = make_character()
    tela = Image.new("RGBA", (20 + n * 60, 100), (255, 0, 255, 255))
    for i in range(n):
        tela.alpha_composite(char, (10 + i * 60, 18))
    return tela.convert("RGB")


class TempDirs:
    """Redireciona data/output/downloads para pastas temporarias."""

    def __enter__(self):
        self._tmp = tempfile.TemporaryDirectory()
        raiz = Path(self._tmp.name)
        self.data, self.output, self.downloads = raiz / "data", raiz / "output", raiz / "downloads"
        self.pending = raiz / "downloads-under-way"
        for p in (self.data, self.output, self.downloads, self.pending):
            p.mkdir()
        self._antigo = {k: os.environ.get(k) for k in (
            "SPRITE_FORGE_DATA", "SPRITE_FORGE_OUTPUT", "SPRITE_FORGE_DOWNLOADS", "SPRITE_FORGE_PENDING_DIRS")}
        os.environ["SPRITE_FORGE_PENDING_DIRS"] = str(self.pending)
        os.environ["SPRITE_FORGE_DATA"] = str(self.data)
        os.environ["SPRITE_FORGE_OUTPUT"] = str(self.output)
        os.environ["SPRITE_FORGE_DOWNLOADS"] = str(self.downloads)
        return self

    def __exit__(self, *exc):
        from sprite_forge.jobs import stop_all_watches

        stop_all_watches()
        for k, v in self._antigo.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self._tmp.cleanup()
