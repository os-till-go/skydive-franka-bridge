// No browser or hardware needed. Exercise the inline controller via its event handlers.
const { test } = require('node:test')
const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { join } = require('node:path')
const vm = require('node:vm')

const html = readFileSync(join(__dirname, '../releases/FR3-Keyboard.html'), 'utf8')
const script = html.match(/<script>([\s\S]+?)<\/script>/)[1]

function setup() {
  const listeners = {}
  const elements = new Map()
  function element() {
    return {
      style: {}, children: [], label: {},
      classList: { add() {}, remove() {}, toggle() {} },
      setAttribute() {},
      addEventListener(name, fn) { listeners[name] = fn },
      replaceChildren() { this.children = [] },
      append(child) { this.children.push(child) },
      prepend(child) {
        this.children.unshift(child)
        child.remove = () => { this.children = this.children.filter(e => e !== child) }
      },
      get lastChild() { return this.children.at(-1) ?? this.label },
    }
  }
  function byId(id) {
    if (!elements.has(id)) elements.set(id, element())
    return elements.get(id)
  }
  const document = { ...element(), getElementById: byId, createElement: element }
  vm.runInNewContext(script, {
    document, window: element(), performance: { now: () => 100 },
    setTimeout() {}, clearTimeout() {}, setInterval() {},
  })
  const press = (key, extras = {}) =>
    listeners.keydown({ key, code: key, preventDefault() {}, ...extras })
  const text = id => byId(id).textContent
  return { byId, listeners, press, text }
}

for (const [step, repeats, actions, changes] of [['5', 1, 5, 1], ['3', 5, 17, 0]]) {
  test('align, preshape and wrap at step ' + step, () => {
    const { press, text } = setup()
    press('Enter')
    press(step)
    for (const key of 'j'.repeat(2 * repeats) + 'i'.repeat(repeats) + 'mn') press(key)
    assert.equal(text('goal'), '✓ 练习完成')
    assert.equal(text('n'), actions)
    assert.equal(text('switches'), changes)
    assert.match(text('q1'), /-100  50  0 mm/)
    assert.match(text('q0'), /0  0  0 mm/)
  })
}

test('Shift rotates temporarily and repeat events do not add steps', () => {
  const { press, listeners, text } = setup()
  press('Enter')
  press('Shift')
  press('D')
  listeners.keyup({ key: 'Shift', shiftKey: false })
  press('q')
  press('q', { repeat: true })
  assert.equal(text('q0'), 'XYZ  0  0  10 mm\nRPY  0  0  5 °')
  assert.equal(text('n'), 2)
})

test('disabled, stopped and blurred controls ignore movement', () => {
  const { byId, press, listeners, text } = setup()
  press('i')
  assert.equal(text('n'), 0)
  byId('enable').onclick()
  listeners.click({ target: { closest: () => ({ dataset: { i: '1', j: '7' } }) } })
  assert.equal(text('h1'), '预抓 30%')
  press('Escape')
  press('i')
  assert.equal(text('n'), 1)
  press('Enter')
  listeners.blur()
  press('j')
  assert.equal(text('n'), 1)
  assert.equal(byId('k10').disabled, true)
  byId('reset').onclick()
  assert.equal(text('n'), 0)
  assert.equal(text('h1'), '张开 0%')
})
