"""
Fluxo completo, simulando o Gemini: o "download" de cada geracao e' um
arquivo gravado na pasta de downloads temporaria.
"""

import os
import time
import unittest
import zipfile
from pathlib import Path

from PIL import Image

from sprite_forge import workflow
from sprite_forge.jobs import ForgeError
from tests.helpers import TempDirs, magenta_sheet, make_character, on_background


def fake_download(pasta: Path, nome: str, img: Image.Image) -> Path:
    time.sleep(0.05)
    destino = pasta / nome
    img.save(destino)
    agora = time.time()
    os.utime(destino, (agora, agora))
    return destino


class FluxoCompletoTest(unittest.TestCase):
    def test_sprite_estilo_animacao(self):
        with TempDirs() as t:
            origem = t.data / "knight.png"
            magenta_sheet(3).save(origem)

            # 1) importar sprite
            dados, previa = workflow.import_sprite(str(origem), "Knight")
            job = dados["job_id"]
            self.assertEqual(dados["quadros_detectados"], 3)
            self.assertTrue(previa.startswith(b"\x89PNG"))

            # 2) preparar estilo (um quadro so')
            prep = workflow.prepare_restyle(job, "dark fantasy", 6, frame=1, extra_instructions="capa vermelha")
            entrada = Path(prep["arquivo_para_anexar"])
            self.assertTrue(entrada.is_file() and entrada.is_absolute())
            self.assertIn("6 de 10", prep["prompt"])
            self.assertIn("capa vermelha", prep["prompt"])
            self.assertIn("Gere uma IMAGEM", prep["prompt"])

            # 3) "Gemini" devolve o personagem sobre branco, em JPEG
            gerado = on_background(make_character(scale=8, color=(20, 20, 20)), size=(1024, 1024))
            fake_download(t.downloads, "Gemini_Generated_Image_a.jpg", gerado)
            dados, previa = workflow.import_gemini_result(job)
            with Image.open(dados["personagem"]) as f:
                personagem = f.copy()
            self.assertEqual(personagem.mode, "RGBA")
            self.assertLess(personagem.width, 1024)  # recortado ao conteudo
            self.assertEqual(personagem.getpixel((personagem.width - 1, 0))[3], 0)  # canto sem fundo

            # 4) animacao pela prancha
            prep = workflow.prepare_animation(job, "andar", 4)
            self.assertEqual(prep["metodo"], "prancha")
            self.assertIn("4 copias", prep["prompt"])
            # simula o Gemini: devolve a prancha em outra resolucao
            with Image.open(prep["arquivo_para_anexar"]) as prancha:
                sim = prancha.resize((prancha.width * 2 // 3, prancha.height * 2 // 3), Image.Resampling.LANCZOS)
            fake_download(t.downloads, "Gemini_Generated_Image_b.png", sim)
            dados, previa = workflow.import_gemini_result(job, ms_per_frame=100)
            self.assertEqual(dados["quadros"], 4)
            self.assertEqual(dados["fatiamento"], "layout da prancha")
            for chave in ("spritesheet", "gif", "zip"):
                self.assertTrue(Path(dados[chave]).is_file(), chave)
            with zipfile.ZipFile(dados["zip"]) as zf:
                nomes = zf.namelist()
            self.assertIn("spritesheet.png", nomes)
            self.assertEqual(sum(n.startswith("frames/") for n in nomes), 4)

            # 5) animacao quadro a quadro (3 downloads)
            prep = workflow.prepare_animation(job, "Pular", 3, method="quadros")
            self.assertEqual(len(prep["prompts"]), 3)
            self.assertIn("NESTA mensagem", prep["prompts"][1])
            for i in range(3):
                pose = on_background(make_character(scale=6), size=(800, 800), pos=(300, 200 - i * 40))
                fake_download(t.downloads, f"pose_{i}.png", pose)
            dados, _ = workflow.import_gemini_result(job)
            self.assertEqual(dados["quadros"], 3)

            status = workflow.job_status(job)
            self.assertEqual(len(status["animations"]), 2)
            self.assertIsNone(status["pending"])
            self.assertEqual(workflow.job_status()["jobs_recentes"][0]["job_id"], job)

    def test_personagem_pronto_por_caminho(self):
        with TempDirs() as t:
            arq = t.data / "heroi.png"
            on_background(make_character(scale=4), size=(400, 400)).save(arq)
            prep = workflow.prepare_animation(image_path=str(arq), action="Defesa / bloqueio")
            self.assertEqual(prep["quadros"], 5)  # quadros ideais da acao
            self.assertTrue(Path(prep["arquivo_para_anexar"]).is_file())


class ErrosTest(unittest.TestCase):
    def test_mensagens_claras(self):
        with TempDirs() as t:
            arq = t.data / "s.png"
            magenta_sheet(1).save(arq)
            job = workflow.import_sprite(str(arq))[0]["job_id"]
            with self.assertRaisesRegex(ForgeError, "Nada aguardando"):
                workflow.import_gemini_result(job)
            with self.assertRaisesRegex(ForgeError, "desconhecido"):
                workflow.prepare_restyle(job, "estilo-que-nao-existe")
            with self.assertRaisesRegex(ForgeError, "frame deve estar"):
                workflow.prepare_restyle(job, frame=9)
            with self.assertRaisesRegex(ForgeError, "ainda nao tem personagem"):
                workflow.prepare_animation(job, "Andar")
            with self.assertRaisesRegex(ForgeError, "n_frames"):
                workflow.prepare_animation(job, "Andar", 12, frame=0)
            workflow.prepare_restyle(job)
            with self.assertRaisesRegex(ForgeError, "espera 1 imagem"):
                workflow.import_gemini_result(job, paths=[str(arq), str(arq)])
            with self.assertRaisesRegex(ForgeError, "invalido"):
                workflow.job_status("../../etc")


if __name__ == "__main__":
    unittest.main()
