(function () {
  "use strict";

  const WORD_LENGTH = 5;
  const MAX_GUESSES = 6;

  const answerWords = ANSWERS.filter((w) => w.length === WORD_LENGTH);
  const validGuesses = new Set(
    VALID_GUESSES.filter((w) => w.length === WORD_LENGTH)
  );

  const KEY_ROWS = [
    ["q", "w", "e", "r", "t", "y", "u", "i", "o", "p"],
    ["a", "s", "d", "f", "g", "h", "j", "k", "l"],
    ["Enter", "z", "x", "c", "v", "b", "n", "m", "Backspace"],
  ];

  const boardEl = document.getElementById("board");
  const keyboardEl = document.getElementById("keyboard");
  const toastEl = document.getElementById("toast");
  const resultEl = document.getElementById("result");
  const resultTextEl = document.getElementById("result-text");
  const playAgainBtn = document.getElementById("play-again");

  let answer = "";
  let currentRow = 0;
  let currentCol = 0;
  let gameOver = false;
  let tiles = [];
  let keyStates = {};

  function pickAnswer() {
    return answerWords[Math.floor(Math.random() * answerWords.length)];
  }

  function showToast(message, duration = 1800) {
    toastEl.textContent = message;
    toastEl.classList.add("show");
    window.clearTimeout(showToast.timer);
    showToast.timer = window.setTimeout(() => {
      toastEl.classList.remove("show");
    }, duration);
  }

  function buildBoard() {
    boardEl.innerHTML = "";
    tiles = [];
    for (let row = 0; row < MAX_GUESSES; row += 1) {
      const rowEl = document.createElement("div");
      rowEl.className = "row";
      rowEl.dataset.row = String(row);
      const rowTiles = [];
      for (let col = 0; col < WORD_LENGTH; col += 1) {
        const tile = document.createElement("div");
        tile.className = "tile";
        tile.setAttribute("aria-label", "empty");
        rowEl.appendChild(tile);
        rowTiles.push(tile);
      }
      boardEl.appendChild(rowEl);
      tiles.push(rowTiles);
    }
  }

  function buildKeyboard() {
    keyboardEl.innerHTML = "";
    KEY_ROWS.forEach((row) => {
      const rowEl = document.createElement("div");
      rowEl.className = "kb-row";
      row.forEach((key) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "key";
        btn.dataset.key = key;
        if (key === "Enter" || key === "Backspace") {
          btn.classList.add("wide");
          btn.textContent = key === "Backspace" ? "⌫" : key;
        } else {
          btn.textContent = key;
        }
        btn.addEventListener("click", () => handleKey(key));
        rowEl.appendChild(btn);
      });
      keyboardEl.appendChild(rowEl);
    });
  }

  function scoreGuess(guess, target) {
    const result = Array(WORD_LENGTH).fill("absent");
    const remaining = {};

    for (let i = 0; i < WORD_LENGTH; i += 1) {
      if (guess[i] === target[i]) {
        result[i] = "correct";
      } else {
        const letter = target[i];
        remaining[letter] = (remaining[letter] || 0) + 1;
      }
    }

    for (let i = 0; i < WORD_LENGTH; i += 1) {
      if (result[i] === "correct") {
        continue;
      }
      const letter = guess[i];
      if (remaining[letter] > 0) {
        result[i] = "present";
        remaining[letter] -= 1;
      }
    }

    return result;
  }

  function updateKeyboard(guess, scores) {
    for (let i = 0; i < WORD_LENGTH; i += 1) {
      const letter = guess[i];
      const score = scores[i];
      const current = keyStates[letter];
      if (current === "correct") {
        continue;
      }
      if (score === "correct" || (score === "present" && current !== "correct")) {
        keyStates[letter] = score;
      } else if (!current) {
        keyStates[letter] = score;
      }
    }

    document.querySelectorAll(".key").forEach((keyBtn) => {
      const key = keyBtn.dataset.key;
      if (!key || key === "Enter" || key === "Backspace") {
        return;
      }
      keyBtn.classList.remove("correct", "present", "absent");
      const state = keyStates[key];
      if (state) {
        keyBtn.classList.add(state);
      }
    });
  }

  function shakeRow(rowIndex) {
    const rowEl = boardEl.querySelector(`.row[data-row="${rowIndex}"]`);
    rowEl.classList.remove("shake");
    void rowEl.offsetWidth;
    rowEl.classList.add("shake");
  }

  function revealRow(rowIndex, guess, scores) {
    return new Promise((resolve) => {
      const rowTiles = tiles[rowIndex];
      let index = 0;

      function revealNext() {
        if (index >= WORD_LENGTH) {
          window.setTimeout(resolve, 200);
          return;
        }
        const tile = rowTiles[index];
        tile.classList.add("reveal");
        window.setTimeout(() => {
          tile.classList.add(scores[index]);
          tile.setAttribute("aria-label", scores[index]);
          index += 1;
          revealNext();
        }, 320);
      }

      revealNext();
    });
  }

  async function submitGuess() {
    if (gameOver || currentCol !== WORD_LENGTH) {
      return;
    }

    const guess = tiles[currentRow].map((tile) => tile.textContent).join("");
    if (!validGuesses.has(guess)) {
      showToast("Not in word list");
      shakeRow(currentRow);
      return;
    }

    const scores = scoreGuess(guess, answer);
    gameOver = guess === answer;
    await revealRow(currentRow, guess, scores);
    updateKeyboard(guess, scores);

    if (gameOver) {
      const tries = currentRow + 1;
      resultTextEl.textContent =
        tries === 1 ? "Amazing!" : `You got it in ${tries}!`;
      resultEl.classList.remove("hidden");
      return;
    }

    currentRow += 1;
    currentCol = 0;

    if (currentRow >= MAX_GUESSES) {
      gameOver = true;
      resultTextEl.textContent = `The word was ${answer.toUpperCase()}`;
      resultEl.classList.remove("hidden");
    }
  }

  function addLetter(letter) {
    if (gameOver || currentCol >= WORD_LENGTH) {
      return;
    }
    const tile = tiles[currentRow][currentCol];
    tile.textContent = letter;
    tile.classList.add("filled");
    tile.setAttribute("aria-label", letter);
    currentCol += 1;
  }

  function removeLetter() {
    if (gameOver || currentCol === 0) {
      return;
    }
    currentCol -= 1;
    const tile = tiles[currentRow][currentCol];
    tile.textContent = "";
    tile.classList.remove("filled");
    tile.setAttribute("aria-label", "empty");
  }

  function handleKey(key) {
    if (key === "Enter") {
      submitGuess();
      return;
    }
    if (key === "Backspace") {
      removeLetter();
      return;
    }
    addLetter(key);
  }

  function onPhysicalKeydown(event) {
    if (gameOver && event.key !== "Enter") {
      return;
    }

    const key = event.key;
    if (key === "Enter") {
      event.preventDefault();
      handleKey("Enter");
      return;
    }
    if (key === "Backspace") {
      event.preventDefault();
      handleKey("Backspace");
      return;
    }
    if (/^[a-zA-Z]$/.test(key)) {
      event.preventDefault();
      handleKey(key.toLowerCase());
    }
  }

  function newGame() {
    answer = pickAnswer();
    currentRow = 0;
    currentCol = 0;
    gameOver = false;
    keyStates = {};
    resultEl.classList.add("hidden");
    buildBoard();
    document.querySelectorAll(".key").forEach((keyBtn) => {
      keyBtn.classList.remove("correct", "present", "absent");
    });
  }

  playAgainBtn.addEventListener("click", newGame);
  document.addEventListener("keydown", onPhysicalKeydown);

  buildKeyboard();
  newGame();
})();
