"use strict";

window.tocflPages = (() => {
  const bankLoads = new Map();
  const bankFiles = { a1: "./bank.json?v=4", "band-a": "./bank-band-a.json?v=8" };
  const usesLocalA1 = document.querySelector("script[data-local-bank]") !== null;
  let pdfLibrary;

  function loadBank(id) {
    if (!bankLoads.has(id)) {
      const load = fetch(bankFiles[id]).then((response) => {
        if (!response.ok) throw new Error("The question bank could not load.");
        return response.json();
      }).catch((error) => {
        bankLoads.delete(id);
        throw error;
      });
      bankLoads.set(id, load);
    }
    return bankLoads.get(id);
  }

  function describe(bankId, id, question, items) {
    const grouped = question.answers.length > 1;
    const suffix = grouped && bankId === "a1" ? `-${items.join("")}` : "";
    const base = bankId === "a1" ? `./media/${id}` : `./media/band-a/${id}`;
    const image = usesLocalA1 && bankId === "a1" ? `${base}.png?items=${items.join(",")}` : `${base}${suffix}.png`;
    return {
      id, bankId, part: question.part, items, choices: question.choices, grouped,
      fullSheet: bankId === "band-a" && grouped && items.length < question.answers.length,
      image,
      numberBox: question.numberBox ?? (bankId === "band-a" && (
        question.mode === "listening" || ["r-sentence", "r-picture"].includes(question.part)
      ) ? [0, 0, 48, 48] : null),
      audio: question.mode === "listening" ? `${base}.mp3` : null,
      questionText: question.text,
      transcript: question.transcript,
      transcriptKind: question.transcriptKind,
      transcriptImage: question.transcriptImage ? `${base}-script.png` : null,
    };
  }

  function draw(bank, { bankId, mode, counts }) {
    const skill = bank.catalog[mode];
    if (!skill) throw new Error("Choose Listening or Reading.");
    const entries = [];
    for (const part of skill.parts) {
      let remaining = counts[part.id] ?? 0;
      if (!Number.isInteger(remaining) || remaining < 0 || remaining > part.available) {
        throw new Error(`Choose 0 to ${part.available} questions for ${part.title}.`);
      }
      const pool = Object.keys(bank.questions).filter((id) => bank.questions[id].part === part.id);
      for (let index = 0; remaining > 0; index += 1) {
        const pick = index + Math.floor(Math.random() * (pool.length - index));
        [pool[index], pool[pick]] = [pool[pick], pool[index]];
        const question = bank.questions[pool[index]];
        const items = Array.from(question.answers, (_, offset) => offset);
        const size = Math.min(remaining, items.length);
        for (let offset = 0; offset < size; offset += 1) {
          const pickItem = offset + Math.floor(Math.random() * (items.length - offset));
          [items[offset], items[pickItem]] = [items[pickItem], items[offset]];
        }
        entries.push(describe(bankId, pool[index], question, items.slice(0, size).sort((a, b) => a - b)));
        remaining -= size;
      }
    }
    if (entries.length === 0) throw new Error("Select at least one question.");
    return { mode, entries };
  }

  function searchText(value) {
    return (value ?? "").normalize("NFKC").toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");
  }

  function matchingIds(bank, query) {
    const code = /^(?:([LR])-)?([QD])?([0-9]{1,8})$/i.exec(query);
    if (code) {
      const [, skill, type, digits] = code;
      const prefixes = skill ? [skill.toLowerCase()] : ["l", "r"];
      const types = type ? [type.toUpperCase()] : ["Q", "D"];
      return prefixes.flatMap((prefix) => types.map((letter) => `${prefix}-${letter}${digits.padStart(8, "0")}`))
        .filter((id) => Object.hasOwn(bank.questions, id));
    }
    const needle = searchText(query);
    if (needle.length < 2) throw new Error("Enter a question code or at least two characters.");
    return Object.entries(bank.questions).filter(([, question]) => (
      searchText(question.text).includes(needle) || searchText(question.transcript).includes(needle)
    )).map(([id]) => id);
  }

  async function lookup({ query, bankId }) {
    const value = query.trim().normalize("NFKC");
    const matches = [];
    let total = 0;
    const limit = 12;
    for (const id of bankId ? [bankId] : Object.keys(bankFiles)) {
      const bank = await loadBank(id);
      const ids = matchingIds(bank, value);
      total += ids.length;
      for (const key of ids.slice(0, limit - matches.length)) {
        const question = bank.questions[key];
        const answers = [...question.answers];
        matches.push({
          ...describe(id, key, question, answers.map((_, index) => index)),
          code: key.slice(2), answers, skill: bank.catalog[question.mode].title,
          partTitle: bank.catalog[question.mode].parts.find((part) => part.id === question.part).title,
        });
      }
    }
    if (!total) throw new Error("No questions matched. Try another code or a shorter phrase.");
    return { matches, total };
  }

  function grade(bank, { entries, responses }) {
    const answers = {};
    let answered = 0;
    let correct = 0;
    for (const { id, items } of entries) {
      for (const index of items) {
        const key = `${id}:${index}`;
        const answer = bank.questions[id].answers[index];
        answers[key] = answer;
        if (responses[key]) answered += 1;
        if (responses[key] === answer) correct += 1;
      }
    }
    return { answers, answered, correct, total: Object.keys(answers).length };
  }

  async function request(path, data) {
    if (path === "/api/lookup") return lookup(data);
    const bank = await loadBank(data.bankId);
    switch (path) {
      case "/api/catalog": return bank.catalog;
      case "/api/draw": return draw(bank, data);
      case "/api/grade": return grade(bank, data);
      default: throw new Error("This operation is unavailable.");
    }
  }

  function loadPdfLibrary() {
    pdfLibrary ??= new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = "./vendor/pdf-lib.min.js";
      script.onload = () => resolve(window.PDFLib);
      script.onerror = () => {
        script.remove();
        reject(new Error("The PDF library could not load. Try again."));
      };
      document.head.append(script);
    }).catch((error) => {
      pdfLibrary = undefined;
      throw error;
    });
    return pdfLibrary;
  }

  async function examPdf(exam, skill) {
    const { PDFDocument, PageSizes, StandardFonts, rgb } = await loadPdfLibrary();
    const pdf = await PDFDocument.create();
    const [width, height] = PageSizes.A4;
    const margin = 32;
    const top = height - 50;
    const bottom = 34;
    const ink = rgb(0.12, 0.15, 0.24);
    const rule = rgb(0.78, 0.8, 0.85);
    const bold = await pdf.embedFont(StandardFonts.HelveticaBold);
    const regular = await pdf.embedFont(StandardFonts.Helvetica);
    const source = exam.bankId === "a1" ? "A1 Public Questions" : "Band A Mock Bank";
    pdf.setTitle(`TOCFL ${source} - ${skill.title}`);

    let page;
    let pen = top;
    for (const entry of exam.entries) {
      const response = await fetch(entry.image);
      if (!response.ok) throw new Error("A question image could not load for the PDF. Try again.");
      const image = await pdf.embedPng(await response.arrayBuffer());
      const size = image.scale(Math.min(
        1 / 2.3, (width - 2 * (margin + 4)) / image.width, (top - bottom - 17) / image.height,
      ));

      if (!page || pen - 17 - size.height < bottom) {
        page = pdf.addPage(PageSizes.A4);
        pen = top;
        page.drawText(`TOCFL ${source} / ${skill.title} Mock Exam`, { x: margin, y: height - 29, font: bold, size: 11, color: ink });
        page.drawLine({ start: { x: margin, y: height - 37 }, end: { x: width - margin, y: height - 37 }, thickness: 0.5, color: rule });
        page.drawText(`Page ${pdf.getPageCount()}`, { x: width - margin - 26, y: 18, font: regular, size: 8, color: ink });
        if (exam.mode === "listening") {
          page.drawText("Play the matching audio tracks in the mock exam.", { x: margin, y: 18, font: regular, size: 8, color: ink });
        }
      } else {
        page.drawLine({ start: { x: margin, y: pen + 3 }, end: { x: width - margin, y: pen + 3 }, thickness: 0.5, color: rule });
      }
      const number = entry.first === entry.last ? `Question ${entry.first}` : `Questions ${entry.first}-${entry.last}`;
      const part = skill.parts.find(({ id }) => id === entry.part).title;
      const blanks = entry.fullSheet ? ` | Blanks ${entry.items.map((item) => item + 1).join(", ")}` : "";
      page.drawText(`${number} | ${entry.id.slice(2)}${blanks}`, { x: margin, y: pen - 8, font: bold, size: 10, color: ink });
      page.drawText(part, { x: width - margin - regular.widthOfTextAtSize(part, 9), y: pen - 8, font: regular, size: 9, color: ink });
      pen -= 17 + size.height;
      page.drawImage(image, { x: margin + 4, y: pen, ...size });
      if (entry.numberBox) {
        const [left, top, right, bottom] = entry.numberBox;
        const scale = size.width / image.width;
        page.drawRectangle({
          x: margin + 4 + left * scale, y: pen + size.height - bottom * scale,
          width: (right - left) * scale, height: (bottom - top) * scale, color: rgb(1, 1, 1),
        });
      }
      pen -= 8;
    }
    return pdf.save();
  }

  async function openPdf(exam, catalog) {
    const preview = window.open("about:blank", "_blank");
    if (preview) {
      preview.opener = null;
      preview.document.title = "TOCFL mock exam";
      preview.document.body.textContent = "Building PDF…";
    }
    try {
      const pdf = await examPdf(exam, catalog[exam.mode]);
      const url = URL.createObjectURL(new Blob([pdf], { type: "application/pdf" }));
      if (preview && !preview.closed) {
        preview.location.replace(url);
      } else {
        const download = document.createElement("a");
        download.href = url;
        download.download = `tocfl-${exam.bankId}-${exam.mode}-mock.pdf`;
        document.body.append(download);
        download.click();
        download.remove();
      }
    } catch (error) {
      if (preview && !preview.closed) preview.close();
      throw error;
    }
  }

  return { request, openPdf };
})();
