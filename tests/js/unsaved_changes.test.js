const test = require('node:test');
const assert = require('node:assert/strict');

global.window = {};
const UnsavedChanges = require('../../app/static/js/unsaved_changes.js');

function field({ tagName = 'INPUT', type = 'text', value = '', checked = false, ignored = false, readOnly = false } = {}) {
    return {
        tagName, type, value, checked, readOnly, events: [],
        closest: selector => (selector === '[data-unsaved-ignore]' && ignored ? {} : null),
        dispatchEvent(event) { this.events.push(event.type); },
    };
}

function panel(fields) {
    return {
        fields,
        querySelectorAll: () => fields,
        contains: el => fields.includes(el),
    };
}

function withConfirm(answer, fn) {
    const asked = [];
    window.confirm = message => { asked.push(message); return answer; };
    try { fn(asked); } finally { delete window.confirm; }
}

test('closing an untouched modal never asks', () => {
    const name = field({ value: 'Arnould' });
    const container = panel([name]);
    UnsavedChanges.snapshot(container);
    withConfirm(false, asked => {
        assert.equal(UnsavedChanges.confirmDiscard(container), true);
        assert.equal(asked.length, 0);
    });
});

test('an edited field asks, and declining keeps the modal open with the edit', () => {
    const name = field({ value: 'Arnould' });
    const container = panel([name]);
    UnsavedChanges.snapshot(container);
    name.value = 'Arnold';
    withConfirm(false, asked => {
        assert.equal(UnsavedChanges.confirmDiscard(container), false);
        assert.equal(asked.length, 1);
    });
    assert.equal(name.value, 'Arnold');
});

test('confirming the discard reverts the edits and notifies dependent UI', () => {
    const name = field({ value: 'Arnould' });
    const toggle = field({ type: 'checkbox', checked: true });
    const untouched = field({ value: 'same' });
    const container = panel([name, toggle, untouched]);
    UnsavedChanges.snapshot(container);
    name.value = 'Arnold';
    toggle.checked = false;
    withConfirm(true, () => assert.equal(UnsavedChanges.confirmDiscard(container), true));
    assert.equal(name.value, 'Arnould');
    assert.equal(toggle.checked, true);
    assert.deepEqual(name.events, ['input', 'change']);
    assert.deepEqual(untouched.events, []);
    assert.equal(UnsavedChanges.isDirty(container), false);
});

test('typing something and then undoing it by hand is not a change', () => {
    const text = field({ tagName: 'TEXTAREA', type: 'textarea', value: 'Summarise' });
    const container = panel([text]);
    UnsavedChanges.snapshot(container);
    text.value = 'Summarise this';
    text.value = 'Summarise';
    assert.equal(UnsavedChanges.isDirty(container), false);
});

test('self-saving and read-only fields are not tracked', () => {
    const autoSaved = field({ type: 'checkbox', checked: false, ignored: true });
    const generatedKey = field({ value: '', readOnly: true });
    const container = panel([autoSaved, generatedKey]);
    UnsavedChanges.snapshot(container);
    autoSaved.checked = true;
    generatedKey.value = 'tr_live_abc';
    assert.equal(UnsavedChanges.isDirty(container), false);
});

test('a modal still loading its values (no baseline) closes without asking', () => {
    const name = field({ value: 'old' });
    const container = panel([name]);
    UnsavedChanges.snapshot(container);
    UnsavedChanges.clear(container);
    name.value = '';
    assert.equal(UnsavedChanges.isDirty(container), false);
});
