import json
import unittest

from sprite_forge import scraper
from sprite_forge.keywords import translate_query
from tests.helpers import TempDirs

# Trecho minimo no formato atual do site (layout /asset/, 2025+).
PAGINA = """
<div id="asset-display">
  <div class="section text-shadow end-border" id="section-1">
    <span class="section-toggle material-symbols-outlined arrow">arrow_drop_down</span>
    <span class="asset-count">[2]</span>
Classes (Male)
  </div>
  <div class="icondisplay">
    <a href="/pc_computer/ragnarokonline/asset/141301/" class="iconlink">
      <div class="iconcontainer"><div class="iconheader" title="Knight">Knight</div>
      <div class="iconbody"><img src="/media/asset_icons/138/141301.png?updated=1" alt="Knight - Ragnarok Online"></div></div>
    </a>
    <a href="/pc_computer/ragnarokonline/asset/141303/" class="iconlink">
      <div class="iconcontainer"><div class="iconheader" title="Lord Knight">Lord Knight</div>
      <div class="iconbody"><img src="/media/asset_icons/138/141303.png" alt="Lord Knight - Ragnarok Online"></div></div>
    </a>
  </div>
  <div class="section text-shadow end-border" id="section-2">
    <span class="asset-count">[1]</span>
Classes (Female)
  </div>
  <div class="icondisplay">
    <a href="/pc_computer/ragnarokonline/asset/141212/" class="iconlink">
      <div class="iconcontainer"><div class="iconheader" title="Knight">Knight</div>
      <div class="iconbody"><img src="/media/asset_icons/138/141212.png" alt="Knight - Ragnarok Online"></div></div>
    </a>
    <a href="https://example.com/pc_computer/outrojogo/asset/999/">fora do jogo</a>
  </div>
  <div class="section text-shadow end-border" id="section-3">
    <span class="asset-count">[1]</span>
Enemies
  </div>
  <div class="icondisplay">
    <a href="/pc_computer/ragnarokonline/asset/126666/" class="iconlink">
      <div class="iconcontainer"><div class="iconheader" title="Poring, Santa Poring, &amp; Angeling">Poring...</div></div>
    </a>
  </div>
</div>
"""


class ParseTest(unittest.TestCase):
    def setUp(self):
        self.entries = scraper.parse_game_page(PAGINA)

    def test_extrai_assets_e_secoes(self):
        self.assertEqual([e.asset_id for e in self.entries], ["141301", "141303", "141212", "126666"])
        self.assertEqual(self.entries[0].section, "Classes (Male)")
        self.assertEqual(self.entries[2].section, "Classes (Female)")
        self.assertEqual(self.entries[3].name, "Poring, Santa Poring, & Angeling")

    def test_url_da_imagem_deduzida_da_miniatura(self):
        self.assertEqual(
            self.entries[0].image_url_guess,
            "https://www.spriters-resource.com/media/assets/138/141301.png",
        )

    def test_busca_com_genero(self):
        r = scraper.search("cavaleiro feminino", self.entries)
        self.assertEqual((r[0].asset_id, r[0].section), ("141212", "Classes (Female)"))
        self.assertEqual(scraper.search("Lorde", self.entries)[0].name, "Lord Knight")
        self.assertEqual(scraper.search("monstro", self.entries)[0].asset_id, "126666")


class IndexTest(unittest.TestCase):
    def test_grava_e_le(self):
        with TempDirs():
            entries = scraper.parse_game_page(PAGINA)
            scraper.save_index(entries, "teste")
            lidos, meta = scraper.load_index()
            self.assertEqual(len(lidos), 4)
            self.assertEqual(meta["source"], "teste")

    def test_indice_antigo_e_ignorado(self):
        with TempDirs() as t:
            (t.data / "sprite_index.json").write_text(
                json.dumps([{"sheet_id": "1", "name": "Knight", "url": "x/sheet/1/"}]), encoding="utf-8"
            )
            self.assertEqual(scraper.load_index(), ([], {}))

    def test_indice_corrompido_nao_quebra(self):
        with TempDirs() as t:
            (t.data / "sprite_index.json").write_text("{nao e json", encoding="utf-8")
            self.assertEqual(scraper.load_index(), ([], {}))


class SegurancaTest(unittest.TestCase):
    def test_so_baixa_do_spriters_resource(self):
        self.assertTrue(scraper.url_permitida("https://www.spriters-resource.com/media/assets/1/1.png"))
        self.assertFalse(scraper.url_permitida("https://evil.example/x.png"))
        self.assertFalse(scraper.url_permitida("http://127.0.0.1/admin"))
        self.assertFalse(scraper.url_permitida("file:///etc/passwd"))


class ZstdTest(unittest.TestCase):
    def test_pagina_em_zstd_e_descompactada(self):
        try:
            from compression import zstd
        except ImportError:
            self.skipTest("Python sem compression.zstd")

        class Resp:
            content = zstd.compress("<a href='/asset/1/'>oi</a>".encode())
            encoding = "utf-8"

        self.assertIn("/asset/1/", scraper._decode_html(Resp()))


class KeywordsTest(unittest.TestCase):
    def test_traducoes(self):
        self.assertEqual(translate_query("Algoz")[0], "assassin cross")
        self.assertEqual(translate_query("Arquimago")[0], "high wizard")
        self.assertEqual(translate_query("Sumo-Sacerdote")[0], "high priest")
        self.assertEqual(translate_query("atirador de elite"), ["sniper"])
        self.assertEqual(translate_query("Feiticeiro"), ["sorcerer"])
        self.assertIn("female", translate_query("cavaleira feminina knight"))

    def test_palavra_inteira(self):
        # "maca" (maca/mace) nao pode disparar dentro de "macaco"
        self.assertNotIn("maces", translate_query("macaco"))


if __name__ == "__main__":
    unittest.main()
