// app/static/js/modal_dialog.js
/* Native <dialog> plumbing shared by every ui.modal_shell modal.
 *
 * open(dialog) shows the modal with showModal(): the browser makes the page
 * behind it inert (no focus or clicks reach it) and draws it in the top layer.
 * finishClose(dialog) closes it once the modal's fade-out has finished.
 * bind(dialog, requestClose, close) routes the browser's own close requests
 * (e.g. the Android back gesture) through the modal's unsaved-changes guard, and
 * runs the modal's close function if the browser ever closes it on its own.
 *
 * Escape stays with each modal's keydown handler, which calls preventDefault():
 * Chrome lets a repeated Escape skip a cancelable `cancel` event, which would
 * close the modal without asking about unsaved changes.
 *
 * The toast container is moved into the topmost open modal, because anything
 * outside the top layer is drawn underneath it.
 */

(function () {
    'use strict';

    function placeToasts() {
        const container = document.getElementById('notification-container');
        if (!container) return;
        const openModals = document.querySelectorAll('dialog.modal-shell[open]');
        const host = openModals.length ? openModals[openModals.length - 1] : document.body;
        if (container.parentElement !== host) host.prepend(container);
    }

    function open(dialog) {
        if (!dialog) return;
        if (!dialog.open) dialog.showModal();
        placeToasts();
    }

    function finishClose(dialog) {
        if (!dialog) return;
        if (dialog.open) dialog.close();
        placeToasts();
    }

    function bind(dialog, requestClose, close) {
        if (!dialog) return;
        dialog.addEventListener('cancel', event => {
            event.preventDefault();
            requestClose();
        });
        dialog.addEventListener('close', () => {
            // Still marked visible: the browser closed it, not our close function.
            if (dialog.classList.contains('opacity-100')) close();
            placeToasts();
        });
    }

    const api = { open, finishClose, bind };
    if (typeof window !== 'undefined') window.ModalDialog = api;
    if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
