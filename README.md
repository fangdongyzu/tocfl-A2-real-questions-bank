# TOCFL Practice

The **TOCFL A2 Real Questions Bank** is an independent practice site built using the publicly released 入門級 materials.

Double-click **Start TOCFL Practice.cmd** to open the local site. Keep the server window open while you practice. The site reads from `Desktop\TOCFL A2 Questions Base` by default.

The question IDs in the supplied folder match the 入門級 worksheet in each index. The site and PDFs use Band A.

Select Listening or Reading, check the parts you want to include, and set a question count for each part. Every mock exam samples the selected parts without repeats. Gap Filling counts individual blanks and shows their shared illustration.

Use **Print / save PDF** from the exam to open the entire draw with question numbers and source codes. Short questions share A4 pages. The PDF viewer can print or save it. Play listening tracks on the exam page. Select **Finish exam** to score your answers and review the answer key.

Open **Question lookup** and enter a code such as `Q00092200` to see the original question and the audio for Listening questions. Select **Show answer** below the question to reveal the answer.

## Use a phone or tablet

On the PC, double-click **Start TOCFL Practice on Wi-Fi.cmd** or run `python server.py --lan`. Connect the phone or tablet to the same Wi-Fi and open the private network address shown in the server window. If the PC has several private network adapters, run `python server.py --lan YOUR_WIFI_IP` with the Wi-Fi adapter's IPv4 address. If Windows asks for firewall access, allow it on your private network.

Tap the arrow beside **Questions** to jump to an exam question. Use **Enlarge image** to read small details, then **Zoom in** to pan around the image.

## Run from a terminal

With Python 3.10 or later, install dependencies and start the server.

```powershell
python -m pip install -r requirements.txt
python server.py --open
```

Pass `--bank "C:\path\to\TOCFL A2 Questions Base"` if you moved the folder. The terminal server listens on `127.0.0.1:8765` by default. The Windows launcher chooses a free local port.

## GitHub Pages

GitHub Pages serves the self-contained build in `docs/`. To rebuild it after changing the site or replacing the local question bank, run the following from the repository.

```powershell
python -m pip install -r requirements.txt
npm install --no-save pdf-lib@1.17.1
python build_pages.py
```

Commit the rebuilt `docs/` and push to the publishing branch. The hosted site's exam draw, scoring, lookup, and PDF export run in the browser.

## Acknowledgement

The questions, answer keys, and audio come from the publicly released question bank provided by the Steering Committee for the Test Of Proficiency–Huayu (SC-TOP). [Official TOCFL study resources](https://tocfl.edu.tw/tocfl/index.php/exam/study_resources/page/7)

This site is for non-profit study and practice. The copyright contact and takedown statement are in the footer of the [published site](https://fangdongyzu.github.io/tocfl-A2-real-questions-bank/).
