"""Vigia de downloads: captura o .tmp que o navegador grava enquanto a janela 'Salvar como' espera."""

import io
import time
import unittest

from PIL import Image

from sprite_forge import jobs, workflow
from tests.helpers import TempDirs, magenta_sheet, make_character, on_background


def jpeg_bytes(img) -> bytes:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=90)
    return buf.getvalue()


def esperar(cond, segundos=5.0):
    limite = time.time() + segundos
    while time.time() < limite:
        if cond():
            return True
        time.sleep(0.05)
    return False


class VigiaTest(unittest.TestCase):
    def test_copia_o_tmp_antes_de_ele_sumir(self):
        with TempDirs() as t:
            destino = t.output / "cap"
            vigia = jobs.DownloadWatcher(destino, time.time(), duracao=10, intervalo=0.05)
            vigia.start()
            try:
                tmp = t.downloads / "2b1c9f.tmp"
                tmp.write_bytes(jpeg_bytes(on_background(make_character(4), size=(300, 300))))
                self.assertTrue(esperar(lambda: (destino / "2b1c9f.img").exists()))
                tmp.unlink()  # a janela "Salvar como" foi fechada
            finally:
                vigia.stop()
            achados = jobs.find_downloaded_images(time.time() - 10, 1, espera_max=0, capturados=destino)
            self.assertEqual(achados[0].name, "2b1c9f.img")

    def test_ignora_tmp_que_nao_e_imagem_e_imagem_cortada(self):
        with TempDirs() as t:
            destino = t.output / "cap"
            (t.downloads / "a.tmp").write_bytes(b"PK\x03\x04 isto e um zip" * 50)
            dados = jpeg_bytes(on_background(make_character(4), size=(300, 300)))
            (t.downloads / "b.tmp").write_bytes(dados[: len(dados) // 2])  # ainda gravando
            vigia = jobs.DownloadWatcher(destino, time.time() - 5, duracao=1)
            vigia.scan_once()
            self.assertFalse((destino / "a.img").exists())
            self.assertTrue((destino / "b.img").exists())
            with self.assertRaises(jobs.ForgeError):  # cortada nao conta como resultado
                jobs.find_downloaded_images(time.time() - 10, 1, espera_max=0, capturados=destino)

    def test_fluxo_completo_sem_salvar_o_arquivo(self):
        with TempDirs() as t:
            origem = t.data / "k.png"
            magenta_sheet(1).save(origem)
            job = workflow.import_sprite(str(origem))[0]["job_id"]
            prep = workflow.prepare_restyle(job, frame=0)
            self.assertIn("Vigia de downloads ligado", prep["captura_automatica"])
            tmp = t.downloads / "e4f0aa.tmp"
            tmp.write_bytes(jpeg_bytes(on_background(make_character(8), size=(1024, 1024))))
            dir_cap = jobs.capture_dir(jobs.load_job(job))
            self.assertTrue(esperar(lambda: (dir_cap / "e4f0aa.img").exists()))
            tmp.unlink()
            dados, _ = workflow.import_gemini_result(job)
            self.assertTrue(dados["personagem"].endswith("character.png"))
            self.assertNotIn(job, jobs._VIGIAS)  # vigia desligado depois de importar
            raw = list((t.output / job / "raw").glob("restyle_*.jpg"))
            self.assertEqual(len(raw), 1)

    def test_pasta_de_downloads_em_andamento_do_app(self):
        """Layout visto em 2026-12-17: downloads-under-way/<n>/<guid>, sem extensao."""
        with TempDirs() as t:
            destino = t.output / "cap"
            vigia = jobs.DownloadWatcher(destino, time.time() - 5, duracao=1)
            sub = t.pending / "9608"
            sub.mkdir()
            (sub / "ad7b8eb1-ed3e").write_bytes(jpeg_bytes(on_background(make_character(4), size=(300, 300))))
            vigia.scan_once()
            (sub / "ad7b8eb1-ed3e").unlink()
            achados = jobs.find_downloaded_images(time.time() - 10, 1, espera_max=0, capturados=destino)
            self.assertEqual(achados[0].name, "9608_ad7b8eb1-ed3e.img")

    def test_mesma_imagem_salva_e_capturada_conta_uma_vez(self):
        with TempDirs() as t:
            destino = t.output / "cap"
            dados = jpeg_bytes(on_background(make_character(4), size=(300, 300)))
            destino.mkdir()
            (destino / "x.img").write_bytes(dados)
            (t.downloads / "Gemini_Generated_Image_x.jpeg").write_bytes(dados)
            achados = jobs.find_downloaded_images(time.time() - 10, 1, espera_max=0, capturados=destino)
            self.assertEqual(len(achados), 1)
            with self.assertRaises(jobs.ForgeError):
                jobs.find_downloaded_images(time.time() - 10, 2, espera_max=0, capturados=destino)


if __name__ == "__main__":
    unittest.main()
