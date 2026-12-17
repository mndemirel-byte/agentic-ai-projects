// Teslimatları araçlara bölüp her araç için en yakın komşu sırasıyla bir rota üretir.
// Kullanım: node index.js --girdi teslimatlar.json --depo IST-01 --arac 3
const fs = require("fs");
const dayjs = require("dayjs");

function argumanlar(argv) {
  const sonuc = { girdi: "teslimatlar.json", depo: null, arac: 2 };
  for (let i = 0; i < argv.length; i += 2) {
    const ad = argv[i];
    const deger = argv[i + 1];
    if (ad === "--girdi") sonuc.girdi = deger;
    else if (ad === "--depo") sonuc.depo = deger;
    else if (ad === "--arac") sonuc.arac = Number(deger);
    else throw new Error(`Bilinmeyen seçenek: ${ad}`);
  }
  if (!sonuc.depo) throw new Error("--depo zorunlu (ör. IST-01)");
  return sonuc;
}

function uzaklik(a, b) {
  return Math.hypot(a.enlem - b.enlem, a.boylam - b.boylam);
}

function enYakinKomsu(baslangic, duraklar) {
  const kalan = [...duraklar];
  const rota = [];
  let konum = baslangic;
  while (kalan.length) {
    kalan.sort((x, y) => uzaklik(konum, x) - uzaklik(konum, y));
    konum = kalan.shift();
    rota.push(konum);
  }
  return rota;
}

function main() {
  const secenek = argumanlar(process.argv.slice(2));
  const veri = JSON.parse(fs.readFileSync(secenek.girdi, "utf8"));
  const depo = veri.depolar[secenek.depo];
  if (!depo) throw new Error(`Depo bulunamadı: ${secenek.depo}`);
  const gruplar = Array.from({ length: secenek.arac }, () => []);
  veri.teslimatlar.forEach((t, i) => gruplar[i % secenek.arac].push(t));
  console.log(`${dayjs().format("DD.MM.YYYY HH:mm")} — ${secenek.depo}, ${secenek.arac} araç`);
  gruplar.forEach((grup, i) => {
    const rota = enYakinKomsu(depo, grup);
    console.log(`Araç ${i + 1}: ${rota.map((d) => d.ad).join(" → ")}`);
  });
}

try {
  main();
} catch (hata) {
  console.error(`Hata: ${hata.message}`);
  process.exit(1);
}
