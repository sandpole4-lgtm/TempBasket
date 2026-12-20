// Проверка: app.js меняет очки на форме сразу при вводе, без сохранения.
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");

const source = fs.readFileSync(path.join(__dirname, "static", "stats", "app.js"), "utf8");

function field(value) {
  return { value: String(value) };
}

const pts = { textContent: "0" };
const played = { checked: false };
const inputs = {
  twos: field(0),
  threes: field(0),
  free: field(0),
};
const row = {
  querySelector(selector) {
    if (selector === ".pts") return pts;
    if (selector === "input[type=checkbox]") return played;
    const match = selector.match(/^\[name\$="-(\w+)"\]$/);
    if (match) return inputs[match[1]];
    throw new Error("unexpected selector " + selector);
  },
};
const protocol = {
  listeners: [],
  querySelectorAll(selector) {
    assert.strictEqual(selector, ".line");
    return [row];
  },
  addEventListener(type, handler) {
    assert.strictEqual(type, "input");
    this.listeners.push(handler);
  },
  input() {
    for (const handler of this.listeners) handler();
  },
};
const sum = { textContent: "0" };
const document = {
  querySelector(selector) {
    if (selector === "#protocol") return protocol;
    if (selector === "#sum") return sum;
    if (selector === "#delete" || selector === ".pair") return null;
    throw new Error("unexpected selector " + selector);
  },
};

vm.runInNewContext(source, { document, console });

function state() {
  return {
    points: String(pts.textContent),
    total: String(sum.textContent),
    played: played.checked,
  };
}

const proof = [];
proof.push(["старт, участие не отмечено", state()]);
assert.deepStrictEqual(state(), { points: "0", total: "0", played: false });

inputs.twos.value = "2";
protocol.input();
proof.push(["ввели 2 двухочковых, участие ещё снято", state()]);
assert.strictEqual(String(pts.textContent), "4");
assert.strictEqual(String(sum.textContent), "0");

played.checked = true;
protocol.input();
proof.push(["отметили «Играл»", state()]);
assert.strictEqual(String(sum.textContent), "4");

inputs.threes.value = "1";
protocol.input();
proof.push(["добавили трёхочковый", state()]);
assert.strictEqual(String(pts.textContent), "7");
assert.strictEqual(String(sum.textContent), "7");

inputs.free.value = "2";
protocol.input();
proof.push(["добавили 2 штрафных", state()]);
assert.strictEqual(String(pts.textContent), "9");
assert.strictEqual(String(sum.textContent), "9");

inputs.twos.value = "3";
protocol.input();
proof.push(["изменили двухочковые с 2 на 3", state()]);
assert.strictEqual(String(pts.textContent), "11");
assert.strictEqual(String(sum.textContent), "11");

console.log("Живой предпросмотр счёта (без сохранения протокола)");
for (const [step, values] of proof) {
  console.log(`  ${step}: очки игрока=${values.points}, сумма команды=${values.total}`);
}
console.log("Свойство подтверждено: числа на форме меняются сразу при вводе.");
