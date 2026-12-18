// app/static/js/unsaved_changes.js
/* Shared unsaved-changes guard for modals.
 *
 * Each modal calls snapshot(panel) once its fields hold their starting values,
 * and confirmDiscard(panel) when the user tries to close it (X, Cancel, backdrop,
 * Escape). If any field differs from the snapshot the user is asked to confirm;
 * confirming restores the snapshot so the discarded edits really are gone.
 * Closes that follow a successful save call the modal's close function directly.
 *
 * Fields that save on their own (e.g. a toggle that calls the API on change) or
 * are read-only opt out with data-unsaved-ignore on the field or an ancestor.
 */

(function () {
    'use strict';

    const snapshots = new WeakMap();

    function trackedFields(container) {
        return Array.from(container.querySelectorAll('input, select, textarea')).filter(field =>
            field.type !== 'button' && field.type !== 'submit' && field.type !== 'reset' &&
            field.type !== 'file' && !field.readOnly && !field.closest('[data-unsaved-ignore]')
        );
    }

    function readField(field) {
        if (field.type === 'checkbox' || field.type === 'radio') return field.checked;
        if (field.tagName === 'SELECT' && field.multiple) {
            return Array.from(field.selectedOptions, option => option.value).join('\u0000');
        }
        return field.value;
    }

    function writeField(field, value) {
        if (field.type === 'checkbox' || field.type === 'radio') {
            field.checked = value;
        } else if (field.tagName === 'SELECT' && field.multiple) {
            const values = new Set(value.split('\u0000'));
            Array.from(field.options).forEach(option => { option.selected = values.has(option.value); });
        } else {
            field.value = value;
        }
    }

    /** Records the current values of every tracked field in the container. */
    function snapshot(container) {
        if (!container) return;
        const values = new Map();
        trackedFields(container).forEach(field => values.set(field, readField(field)));
        snapshots.set(container, values);
    }

    /** Drops the baseline (e.g. while a modal is still loading its values). */
    function clear(container) {
        if (container) snapshots.delete(container);
    }

    /** True when a field present at snapshot time now holds a different value. */
    function isDirty(container) {
        const values = container && snapshots.get(container);
        if (!values) return false;
        return trackedFields(container).some(field => values.has(field) && values.get(field) !== readField(field));
    }

    /**
     * Puts every snapshotted field back to its recorded value. Reverted fields get
     * input/change events so dependent UI (hints, counters, toggles) follows.
     */
    function restore(container) {
        const values = container && snapshots.get(container);
        if (!values) return;
        values.forEach((value, field) => {
            if (!container.contains(field) || readField(field) === value) return;
            writeField(field, value);
            field.dispatchEvent(new Event('input', { bubbles: true }));
            field.dispatchEvent(new Event('change', { bubbles: true }));
        });
    }

    /**
     * Returns true when the modal may close: nothing changed, or the user agreed
     * to discard (in which case the edits are reverted). False keeps it open.
     */
    function confirmDiscard(container) {
        if (!isDirty(container)) return true;
        const message = (window.i18n && window.i18n.discardUnsavedChanges) ||
            'You have unsaved changes. Discard them?';
        if (!window.confirm(message)) return false;
        restore(container);
        return true;
    }

    const api = { snapshot, clear, isDirty, restore, confirmDiscard };
    if (typeof window !== 'undefined') window.UnsavedChanges = api;

    // Node test hook (same pattern as main_utils.js).
    if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
