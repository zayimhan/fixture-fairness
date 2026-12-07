// Every UI string, in Turkish (DECISIONS #37). Components import `tr` only; nothing
// else in the client contains user-facing text.

const MONTHS = [
  "Ocak",
  "Şubat",
  "Mart",
  "Nisan",
  "Mayıs",
  "Haziran",
  "Temmuz",
  "Ağustos",
  "Eylül",
  "Ekim",
  "Kasım",
  "Aralık",
] as const;
const MONTHS_SHORT = [
  "Oca",
  "Şub",
  "Mar",
  "Nis",
  "May",
  "Haz",
  "Tem",
  "Ağu",
  "Eyl",
  "Eki",
  "Kas",
  "Ara",
] as const;
// index = JavaScript getUTCDay(): 0 Sunday … 6 Saturday
const WEEKDAYS = ["Pazar", "Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi"] as const;
// match-day codes of the season file
const DAY_SHORT: Record<string, string> = {
  Mon: "Pt",
  Tue: "Sa",
  Wed: "Ça",
  Thu: "Pe",
  Fri: "Cu",
  Sat: "Ct",
  Sun: "Pz",
};

function parts(iso: string): { day: number; month: number; weekday: number } {
  const d = new Date(`${iso}T00:00:00Z`);
  return { day: d.getUTCDate(), month: d.getUTCMonth(), weekday: d.getUTCDay() };
}

export const tr = {
  appName: "Adil fikstür",
  nav: {
    season: "Sezon",
    plan: "Plan",
    calendar: "Takvim değişikliği",
    real: "Gerçek fikstür",
    label: "Bölümler",
  },
  plan: {
    title: "Plan",
    design: "Kura tasarımı",
    seed: "Kura no",
    run: "Kurayı çek",
    summary: (max: number, total: number, teams: number, breaks: number) =>
      [
        { text: "En yorgun takımın cezası " },
        { strong: `${max} puan` },
        { text: "; toplam " },
        { strong: `${total} puan` },
        { text: ", " },
        { strong: `${teams} takım` },
        { text: " ceza aldı. Seri sayısı " },
        { strong: `${breaks}` },
        { text: " (cezaya dahil değil)." },
      ],
  },
  map: {
    title: "Sezon haritası",
    label: "Sezon haritası: satırlar takımlar, sütunlar haftalar",
    legendGame: "maç; hafta içindeki yeri gün sırası",
    legendEuropeHome: "Avrupa maçı, iç saha",
    legendEuropeAway: "Avrupa maçı, deplasman",
    legendPenalty: "ceza puanı",
    weekBreak: "ara",
    week: (n: number) => `${n}. hafta`,
    columns: { eu: "Avrupa", league: "Lig", total: "Toplam", breaks: "Seri" },
    teamButton: (team: string, total: number) => `${team}, toplam ceza ${total} puan`,
    gameLabel: (team: string, week: number, opponent: string, venue: string, date: string, points: number) =>
      `${team}, ${week}. hafta, ${opponent} (${venue}), ${date}, ${points ? `${points} puan ceza` : "ceza yok"}`,
  },
  venue: { home: "iç saha", away: "deplasman" },
  explain: {
    gameTitle: "Seçili maç",
    teamTitle: "Seçili takım",
    hint: "Bir maça ya da takım adına tıklayın; Esc seçimi kaldırır.",
    gameLine: (week: number, date: string, home: string, away: string) =>
      `${week}. hafta · ${date} · ${home} – ${away}`,
    noPenalty: (team: string) => `${team}: bu maç için ceza yok.`,
    noPenaltyShort: "ceza yok",
    teamNone: (team: string) => `${team} bu planda hiç ceza almadı.`,
    teamTotal: (team: string, total: number, eu: number, league: number) =>
      `${team}: toplam ${total} puan (Avrupa dinlenmesi ${eu}, lig dinlenmesi ${league}).`,
    item: {
      eu_after: (team: string, other: string, opp: string, venue: string) =>
        `${team}: ${other} günkü Avrupa maçından (${opp}, ${venue}) sonra`,
      eu_before: (team: string, other: string, opp: string, venue: string) =>
        `${team}: ${other} günkü Avrupa maçından (${opp}, ${venue}) önce`,
      league: (team: string, other: string) => `${team}: ${other} günkü lig maçından sonra`,
    },
    rest: (rest: number, required: number) => `${rest} gün dinlenme, ${required} gerekli`,
    points: (p: number) => `${p} puan`,
  },
  date: {
    long: (iso: string) => {
      const p = parts(iso);
      return `${WEEKDAYS[p.weekday]} ${p.day} ${MONTHS[p.month]}`;
    },
    dayMonth: (iso: string) => {
      const p = parts(iso);
      return `${p.day} ${MONTHS[p.month]}`;
    },
    short: (iso: string) => {
      const p = parts(iso);
      return `${p.day} ${MONTHS_SHORT[p.month]}`;
    },
    dayCode: (code: string) => DAY_SHORT[code] ?? code,
  },
} as const;

export type SummaryPart = { text: string } | { strong: string };
