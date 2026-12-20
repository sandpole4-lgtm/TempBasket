// Предпросмотр помогает при вводе. Django проверит все числа повторно.
const protocol = document.querySelector('#protocol');
if (protocol) {
  function recount() {
    let total = 0;
    for (const row of protocol.querySelectorAll('.line')) {
      const read = name => Number(row.querySelector('[name$="-' + name + '"]').value);
      const points = 2 * read('twos') + 3 * read('threes') + read('free');
      row.querySelector('.pts').textContent = points;
      if (row.querySelector('input[type=checkbox]').checked) total += points;
    }
    document.querySelector('#sum').textContent = total;
  }
  protocol.addEventListener('input', recount);
  recount();
}

const deletion = document.querySelector('#delete');
if (deletion) {
  deletion.addEventListener('submit', event => {
    if (!confirm('Удалить этот матч и все его показатели?')) event.preventDefault();
  });
}

const pair = document.querySelector('.pair');
if (pair) {
  const [first, second] = pair.querySelectorAll('select');
  function checkPair() {
    second.setCustomValidity(first.value === second.value ? 'Выберите двух разных игроков.' : '');
  }
  pair.addEventListener('change', checkPair);
  checkPair();
}
