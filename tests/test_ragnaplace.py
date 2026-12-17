"""RagnaPlace sem rede: o servico de render e' simulado."""

import io
import re
import unittest

from PIL import Image

from sprite_forge import ragnaplace, scraper, workflow
from tests.helpers import TempDirs


def png(cor=(200, 30, 30), largura=20) -> bytes:
    img = Image.new("RGBA", (largura, 40), (0, 0, 0, 0))
    img.paste(Image.new("RGBA", (largura, 30), cor + (255,)), (0, 10))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


class FakeResp:
    def __init__(self, status, content=b""):
        self.status_code, self.content = status, content


class FakeSession:
    """Responde por (acao, quadro); o que nao estiver no mapa vira 404."""

    def __init__(self, quadros: dict[tuple[int, int], bytes]):
        self.quadros, self.pedidos = quadros, []
        self.headers = {}

    def get(self, url, timeout=0):
        a, f = map(int, re.search(r"action-(\d+)_frame-(\d+)", url).groups())
        self.pedidos.append(url)
        dados = self.quadros.get((a, f))
        return FakeResp(200, dados) if dados else FakeResp(404)

    def close(self):
        pass


class ChavesTest(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(ragnaplace.parse_key("rp:7"), ragnaplace.SpriteRef(7))
        self.assertEqual(ragnaplace.parse_key("RP:7:f"), ragnaplace.SpriteRef(7, female=True))
        self.assertIsNone(ragnaplace.parse_key("141301"))
        self.assertIsNone(ragnaplace.parse_key("rp:abc"))

    def test_url_do_render(self):
        url = ragnaplace.render_url(ragnaplace.SpriteRef(20, female=True), 9, 2)
        self.assertIn("job-20_gender-0_action-9_frame-2", url)
        self.assertNotIn("gender", ragnaplace.render_url(ragnaplace.SpriteRef(7), 1, 0))

    def test_monstro_x_classe(self):
        self.assertTrue(ragnaplace.SpriteRef(1002).is_monster)
        self.assertFalse(ragnaplace.SpriteRef(4054).is_monster)


class BuscaTest(unittest.TestCase):
    def busca(self, q):
        return [e.asset_id for e in scraper.search(q, ragnaplace.catalog_entries(), limit=3)]

    def test_nomes_do_bro(self):
        self.assertEqual(self.busca("cavaleiro")[0], "rp:7")
        self.assertEqual(self.busca("cavaleiro feminino")[0], "rp:7:f")
        self.assertEqual(self.busca("algoz")[0], "rp:4013")
        self.assertEqual(self.busca("odalisca")[0], "rp:20:f")  # so' existe feminina
        self.assertEqual(self.busca("poring")[0], "rp:1002")


class DownloadTest(unittest.TestCase):
    def test_pula_repeticao_e_para_no_404(self):
        a, b, c = png((200, 0, 0)), png((0, 200, 0)), png((0, 0, 200))
        sess = FakeSession({(9, 0): a, (9, 1): b, (9, 2): b, (9, 3): c})
        with TempDirs():
            quadros = ragnaplace.fetch_action(sess, ragnaplace.SpriteRef(7), 9)
        self.assertEqual(len(quadros), 3)

    def test_render_que_repete_para_sempre(self):
        x = png()
        sess = FakeSession({(65, f): x for f in range(30)})
        with TempDirs():
            quadros = ragnaplace.fetch_action(sess, ragnaplace.SpriteRef(7), 65)
        self.assertEqual(len(quadros), 1)
        self.assertLessEqual(len(sess.pedidos), 4)

    def test_corta_sequencia_reserva_de_monstro(self):
        """Depois do ultimo quadro real, o render repete a MESMA sequencia em todas as acoes."""
        # A reserva depende do INDICE do quadro (igual em todas as acoes) e vai ate' o limite.
        reserva = [png((9, 9, 7 * k), largura=10 + k) for k in range(30)]
        d0, d1, d2 = png((90, 0, 0)), png((91, 0, 0)), png((92, 0, 0))
        proprios = {
            1: [png((200, 0, 0)), png((180, 0, 0)), png((160, 0, 0))],      # parado: 3 + reserva
            9: [png((0, 200, 0)), png((0, 180, 0)), png((0, 160, 0))],      # andar: 3 + reserva
            25: [d0, d1, d2],                                                # dano: 3, depois 404
            33: [d0, d1, d2, png((40, 40, 40)), png((30, 30, 30))],         # morto: comeca igual ao dano
        }
        quadros = {}
        for acao, seq in proprios.items():
            limite = 30 if acao in (1, 9) else len(seq)
            for f in range(limite):
                quadros[(acao, f)] = seq[f] if f < len(seq) else reserva[f]
        orig = ragnaplace.requests.Session
        ragnaplace.requests.Session = lambda: FakeSession(quadros)
        try:
            with TempDirs():
                _, _, movimentos = ragnaplace.build_sheet(
                    ragnaplace.SpriteRef(1039), "SW", ["parado", "andar", "dano", "morto"])
        finally:
            ragnaplace.requests.Session = orig
        self.assertEqual({m: len(i) for m, i in movimentos.items()},
                         {"parado": 3, "andar": 3, "dano": 3, "morto": 5})

    def test_cache_evita_pedir_de_novo(self):
        sess = FakeSession({(1, 0): png(), (1, 1): png((0, 90, 0))})
        with TempDirs():
            ragnaplace.fetch_action(sess, ragnaplace.SpriteRef(7), 1)
            antes = len(sess.pedidos)
            ragnaplace.fetch_action(sess, ragnaplace.SpriteRef(7), 1)
        self.assertEqual(len(sess.pedidos), antes)


class FluxoTest(unittest.TestCase):
    def test_get_sprite_monta_folha_com_movimentos(self):
        quadros = {}
        for movimento, n in (("parado", 3), ("andar", 4), ("ataque", 2)):
            acao = ragnaplace.PLAYER_MOTIONS[movimento] * 8 + 1  # direcao SW
            for f in range(n):
                quadros[(acao, f)] = png((40 * f, 100, 30 * n), largura=18 + f)
        original = ragnaplace.requests.Session
        ragnaplace.requests.Session = lambda: FakeSession(quadros)
        try:
            with TempDirs():
                dados, previa = workflow.get_sprite("rp:7", "sw", ["parado", "andar", "ataque"])
                status = workflow.job_status(dados["job_id"])
        finally:
            ragnaplace.requests.Session = original
        self.assertEqual(dados["quadros_detectados"], 9)
        self.assertEqual(dados["quadros_por_movimento"], {"parado": "0-2", "andar": "3-6", "ataque": "7-8"})
        self.assertEqual(status["source"]["asset_id"], "rp:7")
        self.assertTrue(previa.startswith(b"\x89PNG"))

    def test_erros_claros(self):
        with TempDirs():
            with self.assertRaisesRegex(workflow.ForgeError, "direction"):
                workflow.get_sprite("rp:7", "XX")
            with self.assertRaisesRegex(workflow.ForgeError, "desconhecido"):
                workflow.get_sprite("rp:7", "S", ["voar"])


if __name__ == "__main__":
    unittest.main()
