const rarityPalette = {
  N: { label: "Common", color: "#bdc3c7" },
  R: { label: "Rare", color: "#3498db" },
  SR: { label: "Super Rare", color: "#9b59b6" },
  SSR: { label: "Ultra", color: "#e67e22" },
  UR: { label: "Legend", color: "#f1c40f" },
  LR: { label: "Mythic", color: "#00f5d4" },
  SCR: { label: "Secret", color: "#ff6f91" },
  DIVINE: { label: "Divine", color: "#7f00ff" },
  MYTHIC: { label: "Mythic", color: "#c0392b" },
};

const samplePool = [
  {
    name: "Nfirea Bareare",
    rarity: "N",
    series: "Overlord",
    image: "https://static.wikia.nocookie.net/overlordmaruyama/images/9/99/Nfirea_Databook.png/revision/latest?cb=20170516073803",
  },
  {
    name: "Megumi Fushiguro",
    rarity: "SR",
    series: "Jujutsu Kaisen",
    image: "https://i.pinimg.com/736x/77/1f/bc/771fbc376ae658a3534fc8a14c69d663.jpg",
  },
  {
    name: "Shalltear Bloodfallen",
    rarity: "SSR",
    series: "Overlord",
    image: "https://i.pinimg.com/736x/a1/be/bf/a1bebf6101152744b2fcdec2cc2c552d.jpg",
  },
  {
    name: "Ainz Ooal Gown",
    rarity: "UR",
    series: "Overlord",
    image: "https://i.pinimg.com/736x/c2/91/8b/c2918b780ed9c4135795199ded3b88c6.jpg",
  },
  {
    name: "Satoru Gojo (Unlimited Void)",
    rarity: "LR",
    series: "Jujutsu Kaisen",
    image: "https://i.pinimg.com/736x/67/4b/a3/674ba33c66b9273781eb21cc345852a2.jpg",
  },
  {
    name: "Sukuna (King of Curses)",
    rarity: "SCR",
    series: "Jujutsu Kaisen",
    image: "https://i.pinimg.com/736x/04/02/e0/0402e017526a5232ca7f723dbf18a956.jpg",
  },
  {
    name: "Rubedo",
    rarity: "MYTHIC",
    series: "Overlord",
    image: "https://i.pinimg.com/736x/83/d6/ba/83d6bacc7b45ee3387fb5859eb2c22f0.jpg",
  },
];

const rarityWeights = {
  N: 35,
  R: 20,
  SR: 10,
  SSR: 7,
  UR: 3,
  LR: 1,
  SCR: 0.5,
  DIVINE: 0.1,
  MYTHIC: 0.05,
};

const printCounters = {};

const cardArt = document.getElementById("cardArt");
const cardRarity = document.getElementById("cardRarity");
const cardName = document.getElementById("cardName");
const cardSeries = document.getElementById("cardSeries");
const cardPrint = document.getElementById("cardPrint");
const rollButton = document.getElementById("rollButton");

const expeditionConfig = {
  scout: {
    duration: 20 * 60 * 1000,
    label: "Reconnaissance Stellaire",
    emoji: "🌠",
  },
  voyage: {
    duration: 60 * 60 * 1000,
    label: "Voyage des Mirages",
    emoji: "🚀",
  },
  abyss: {
    duration: 3 * 60 * 60 * 1000,
    label: "Fracture de l'Abysse",
    emoji: "💎",
  },
};

const expeditionState = {};

function weightedRoll() {
  const total = Object.values(rarityWeights).reduce((acc, value) => acc + value, 0);
  const roll = Math.random() * total;
  let cumulative = 0;
  let chosenRarity = "N";

  for (const [rarity, weight] of Object.entries(rarityWeights)) {
    cumulative += weight;
    if (roll <= cumulative) {
      chosenRarity = rarity;
      break;
    }
  }

  const candidates = samplePool.filter((card) => card.rarity === chosenRarity);
  return candidates[Math.floor(Math.random() * candidates.length)] || samplePool[0];
}

function formatPrint(cardName) {
  printCounters[cardName] = (printCounters[cardName] || 0) + 1;
  const value = printCounters[cardName];
  if (value > 999) {
    return "X";
  }
  return `#${String(value).padStart(3, "0")}`;
}

function animateCardReveal(card) {
  const palette = rarityPalette[card.rarity] || rarityPalette.N;
  cardArt.style.setProperty("background-image", `url('${card.image}')`);
  cardArt.animate(
    [
      { transform: "scale(0.9)", filter: "brightness(0.6)" },
      { transform: "scale(1)", filter: "brightness(1)" },
    ],
    { duration: 450, easing: "ease-out" }
  );

  cardRarity.textContent = `${card.rarity} · ${palette.label}`;
  cardRarity.style.background = `linear-gradient(135deg, ${palette.color}33, ${palette.color}55)`;
  cardRarity.style.color = palette.color;
  cardName.textContent = card.name;
  cardSeries.textContent = `Série : ${card.series}`;
  cardPrint.textContent = formatPrint(card.name);
}

if (rollButton) {
  rollButton.addEventListener("click", () => {
    const card = weightedRoll();
    animateCardReveal(card);
  });
}

function startExpedition(key) {
  const config = expeditionConfig[key];
  if (!config) return;

  const now = Date.now();
  expeditionState[key] = {
    start: now,
    end: now + config.duration,
    completed: false,
  };
  updateExpeditionUI(key);
}

function updateExpeditionUI(key) {
  const config = expeditionConfig[key];
  const state = expeditionState[key];
  const progressBar = document.querySelector(`.expedition-card[data-difficulty="${key}"] .progress .bar`);
  const etaLabel = document.querySelector(`.eta[data-difficulty="${key}"]`);

  if (!progressBar || !etaLabel || !config) return;

  if (!state) {
    progressBar.style.width = "0%";
    etaLabel.textContent = "Libre";
    return;
  }

  const now = Date.now();
  const total = config.duration;
  const elapsed = Math.min(now - state.start, total);
  const percentage = Math.min(100, Math.round((elapsed / total) * 100));
  progressBar.style.width = `${percentage}%`;

  const remaining = state.end - now;
  if (state.completed || remaining <= 0) {
    state.completed = true;
    progressBar.style.width = "100%";
    etaLabel.textContent = "Mission terminée";
    return;
  }

  const minutes = Math.ceil(remaining / 60000);
  if (minutes >= 60) {
    const hours = Math.floor(minutes / 60);
    const mins = minutes % 60;
    etaLabel.textContent = `${hours}h ${String(mins).padStart(2, "0")}m`;
  } else {
    etaLabel.textContent = `${minutes} min`;
  }
}

function tickExpeditions() {
  Object.keys(expeditionConfig).forEach((key) => {
    if (expeditionState[key]) {
      const remaining = expeditionState[key].end - Date.now();
      if (remaining <= 0) {
        expeditionState[key].completed = true;
      }
    }
    updateExpeditionUI(key);
  });
}

setInterval(tickExpeditions, 1000);

Array.from(document.querySelectorAll(".launch")).forEach((button) => {
  button.addEventListener("click", () => {
    const difficulty = button.dataset.difficulty;
    startExpedition(difficulty);
  });
});

// Initial fill for UI
Object.keys(expeditionConfig).forEach((key) => updateExpeditionUI(key));
