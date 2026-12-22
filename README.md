# TOCFL Practice

**TOCFL Practice** is an independent study site with two question banks, **A1入門級公開考題** and **模擬題庫Band A**.

Open the [GitHub Pages site](https://fangdongyzu.github.io/tocfl-A2-real-questions-bank/) or double-click **Start TOCFL Practice.cmd** to run the bundled site locally. Keep the server window open while you practice locally.

Select a bank and Listening or Reading, then choose the parts and question counts. Every mock exam samples the selected parts without repeats. Gap Filling and Paragraph Completion count individual blanks. For a shared Band A sheet, follow the listed blank numbers.

Use **Print / save PDF** to export the current draw with its question numbers and source codes. Use the audio controls to listen, and open **Listening transcript** to read the script. Band A uses the official scripts. A1 transcripts are automatic and may contain errors. Select **Finish exam** to score your answers and review the answer key.

Open **Question lookup** and enter an original code such as `Q00092200` or a short Chinese phrase. Phrase results use available question text and listening transcripts. Search either bank or both. Listening results include audio and a transcript. Select **Show answer** to reveal the answer.

## Use a phone or tablet

On the PC, double-click **Start TOCFL Practice on Wi-Fi.cmd** or run `python server.py --lan`. Connect the phone or tablet to the same Wi-Fi and open the private network address shown in the server window. If the PC has several private network adapters, run `python server.py --lan YOUR_WIFI_IP` with the Wi-Fi adapter's IPv4 address. If Windows asks for firewall access, allow it on your private network.

Tap the arrow beside **Questions** to jump to an exam question. Use **Enlarge image** to read small details, then **Zoom in** to pan around the image.

## Run from a terminal

With Python 3.10 or later, install dependencies and start the server.

```powershell
python -m pip install -r requirements.txt
python server.py --open
```

The local server uses `Desktop\TOCFL A2 Questions Base` for A1 when the folder is available and falls back to the bundled bank otherwise. Pass `--bank "C:\path\to\TOCFL A2 Questions Base"` to use a different A1 source folder. The terminal server listens on `127.0.0.1:8765` by default. The Windows launcher chooses a free local port.

## GitHub Pages

GitHub Pages serves the self-contained build in `docs/`. After editing files in `web/`, copy the site into `docs/` from the repository.

```powershell
python build_pages.py --site-only
```

Run `python build_pages.py --bank PATH` to rebuild A1 from a source folder. Run `python build_band_a.py PATH --ffmpeg PATH_TO_FFMPEG` to rebuild Band A from the official Traditional Chinese archives. Organize the extracted files by skill and part, for example `L_Picture Description/T/`, `L_Picture Description/MP3/`, and `L_Picture Description/Listening Script/`, with the corresponding answer key in `L_Picture Description/Answer.xlsx`. The import includes questions with available Traditional Chinese sheets. Optional `--metadata` files provide supplementary text or transcripts keyed by media ID such as `l-Q00092200`.

Commit the rebuilt `docs/` to the publishing branch. The hosted site's exam draw, scoring, lookup, and PDF export run in the browser.

## Acknowledgement

The questions, answer keys, and audio come from public materials provided by the Steering Committee for the Test Of Proficiency–Huayu (SC-TOP). [Official A1 study resources](https://tocfl.edu.tw/tocfl/index.php/exam/study_resources/page/7) · [Official Band A mock question bank](https://tocfl.edu.tw/tocfl/index.php/exam/test/page/1?pressBtn=%28%E9%A1%8C%E5%BA%AB%29)

This site is for non-profit study and practice. For copyright concerns, email [tristanlpd@gmail.com](mailto:tristanlpd@gmail.com) to request removal of the site.
