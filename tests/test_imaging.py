import io
import unittest

import numpy as np
from PIL import Image, ImageDraw

from sprite_forge import imaging
from tests.helpers import magenta_sheet, make_character, on_background


def alpha_at(img, xy):
    return img.convert("RGBA").getpixel(xy)[3]


class RemoveBackgroundTest(unittest.TestCase):
    def setUp(self):
        self.char = make_character(scale=4)  # 160x256
        self.img = on_background(self.char, size=(400, 400), pos=(120, 72))
        self.out = imaging.remove_background(self.img)

    def test_fundo_externo_some(self):
        self.assertEqual(alpha_at(self.out, (2, 2)), 0)
        self.assertEqual(alpha_at(self.out, (399, 200)), 0)

    def test_branco_do_personagem_fica(self):
        # olho branco 8x8 dentro da cabeca (x 20-21, y 5-6 no sprite, escala 4)
        self.assertEqual(alpha_at(self.out, (120 + 20 * 4 + 2, 72 + 5 * 4 + 2)), 255)

    def test_vao_fechado_entre_braco_e_corpo_some(self):
        # vao em x 28-35, y 20-31 no sprite
        self.assertEqual(alpha_at(self.out, (120 + 31 * 4, 72 + 25 * 4)), 0)

    def test_manter_vaos_quando_pedido(self):
        out = imaging.remove_background(self.img, enclosed_holes=False)
        self.assertEqual(alpha_at(out, (120 + 31 * 4, 72 + 25 * 4)), 255)

    def test_magenta_removido_em_toda_parte(self):
        out = imaging.remove_background(magenta_sheet(2))
        a = np.array(out)
        magenta = (a[:, :, 0] > 200) & (a[:, :, 1] < 60) & (a[:, :, 2] > 200)
        self.assertFalse((magenta & (a[:, :, 3] > 0)).any())

    def test_imagem_ja_transparente_fica_intacta(self):
        out = imaging.remove_background(self.char)
        self.assertEqual(np.array(out).tobytes(), np.array(self.char).tobytes())


class FragmentsTest(unittest.TestCase):
    def test_remove_marca_longe_e_mantem_particula_perto(self):
        img = Image.new("RGBA", (500, 500), (0, 0, 0, 0))
        img.alpha_composite(make_character(scale=3), (150, 100))
        d = ImageDraw.Draw(img)
        d.rectangle([470, 470, 485, 485], fill=(90, 90, 90, 255))   # marca no canto
        d.rectangle([280, 150, 285, 155], fill=(255, 220, 0, 255))  # particula perto do corpo
        out = imaging.remove_stray_fragments(img)
        self.assertEqual(alpha_at(out, (477, 477)), 0)
        self.assertEqual(alpha_at(out, (282, 152)), 255)
        self.assertEqual(alpha_at(out, (150 + 20 * 3, 100 + 30 * 3)), 255)


class SliceTest(unittest.TestCase):
    def test_fatia_folha_magenta(self):
        frames = imaging.slice_frames(imaging.remove_background(magenta_sheet(3)))
        self.assertEqual(len(frames), 3)
        self.assertEqual(frames[0].image.size, (28, 64))  # recorte justo (x 12..39)


class BoardTest(unittest.TestCase):
    def test_proporcao_suportada_para_1_a_8_quadros(self):
        char = make_character(scale=2)
        for n in range(1, 9):
            board, layout = imaging.build_pose_board(char, n)
            alvo = imaging.SUPPORTED_RATIOS[layout["aspect"]]
            self.assertAlmostEqual(board.width / board.height, alvo, delta=alvo * 0.02, msg=f"n={n}")
            self.assertEqual(len(layout["cells"]), n)
            self.assertLessEqual(max(board.size), 2048)

    def test_ida_e_volta_pelo_layout(self):
        board, layout = imaging.build_pose_board(make_character(scale=2), 4)
        # Simula o Gemini: devolve 1024 px de largura, em JPEG (ruido de compressao)
        f = 1024 / board.width
        volta = board.resize((1024, round(board.height * f)), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        volta.save(buf, "JPEG", quality=85)
        volta = Image.open(io.BytesIO(buf.getvalue()))
        quadros = imaging.split_by_layout(volta, layout)
        self.assertEqual(len(quadros), 4)
        self.assertEqual(len({q.size for q in quadros}), 1)  # todos do mesmo tamanho
        for q in quadros:
            self.assertIsNotNone(q.getbbox())

    def test_celula_vazia_dispara_erro(self):
        board, layout = imaging.build_pose_board(make_character(scale=2), 3)
        vazio = Image.new("RGB", board.size, (255, 255, 255))
        ImageDraw.Draw(vazio).rectangle([5, 5, 40, 80], fill=(10, 10, 10))
        with self.assertRaises(ValueError):
            imaging.split_by_layout(vazio, layout)


class SplitByContentTest(unittest.TestCase):
    def test_tira_com_arma_solta_ainda_da_4_quadros(self):
        char = make_character(scale=2)
        tira = Image.new("RGBA", (800, 200), (255, 255, 255, 255))
        for i in range(4):
            tira.alpha_composite(char, (40 + i * 200, 40))
        # "arma" separada do corpo do quadro 2 por um vao pequeno
        ImageDraw.Draw(tira).rectangle([40 + 200 + 84, 60, 40 + 200 + 95, 64], fill=(200, 200, 0, 255))
        quadros, metodo = imaging.split_by_content(tira.convert("RGB"), 4)
        self.assertEqual(len(quadros), 4)
        self.assertEqual(metodo, "conteudo")

    def test_quadros_grudados_caem_para_colunas_iguais(self):
        tira = Image.new("RGB", (400, 100), (255, 255, 255))
        ImageDraw.Draw(tira).rectangle([20, 20, 380, 80], fill=(0, 0, 0))
        quadros, metodo = imaging.split_by_content(tira, 4)
        self.assertEqual((len(quadros), metodo), (4, "colunas-iguais"))


class OutputTest(unittest.TestCase):
    def test_folha_nao_amplia_quadro_menor(self):
        alto = Image.new("RGBA", (20, 50), (255, 0, 0, 255))
        baixo = Image.new("RGBA", (20, 30), (0, 0, 255, 255))
        folha, celula = imaging.build_grid_sheet([alto, baixo], columns=2)
        self.assertEqual(celula, (20, 50))
        a = np.array(folha)
        coluna_do_baixo = a[:, 20 + 10, 3]
        self.assertEqual(int((coluna_do_baixo > 0).sum()), 30)  # continua com 30 px de altura
        self.assertEqual(coluna_do_baixo[-1], 255)               # apoiado no chao

    def test_gif_tem_todos_os_quadros(self):
        quadros = [make_character(), make_character(color=(30, 160, 30))]
        gif = Image.open(io.BytesIO(imaging.build_gif(quadros)))
        self.assertEqual(gif.n_frames, 2)

    def test_previa_e_png_pequeno(self):
        dados = imaging.preview_png(Image.new("RGBA", (3000, 1000), (255, 0, 0, 255)), max_side=512)
        img = Image.open(io.BytesIO(dados))
        self.assertEqual(img.format, "PNG")
        self.assertEqual(max(img.size), 512)


if __name__ == "__main__":
    unittest.main()
