/**
 * drag_drop.js — Drag-and-drop timetable editing for Timetable Pro.
 * Uses the HTML5 native Drag & Drop API. No external libraries required.
 */

let dragEnabled = false;
let dragSource  = null;   // source <td> element
let undoStack   = [];     // last 10 moves for undo

/** Called by the edit-mode toggle checkbox in timetable.html */
function setDragEnabled(enabled) {
  dragEnabled = enabled;
  const cells = document.querySelectorAll('.tt-cell');
  cells.forEach(cell => {
    cell.draggable = enabled && cell.dataset.subjectId !== undefined;
  });
  if (enabled) {
    document.querySelectorAll('.tt-cell:not(.empty-cell)').forEach(attachDragListeners);
    document.querySelectorAll('.tt-cell').forEach(attachDropListeners);
  } else {
    document.querySelectorAll('.tt-cell').forEach(removeDragListeners);
  }
}

function attachDragListeners(cell) {
  cell.addEventListener('dragstart', onDragStart);
  cell.addEventListener('dragend',   onDragEnd);
}

function attachDropListeners(cell) {
  cell.addEventListener('dragover',  onDragOver);
  cell.addEventListener('dragleave', onDragLeave);
  cell.addEventListener('drop',      onDrop);
}

function removeDragListeners(cell) {
  cell.removeEventListener('dragstart', onDragStart);
  cell.removeEventListener('dragend',   onDragEnd);
  cell.removeEventListener('dragover',  onDragOver);
  cell.removeEventListener('dragleave', onDragLeave);
  cell.removeEventListener('drop',      onDrop);
  cell.draggable = false;
}

/* ── Drag events ────────────────────────────────────────── */
function onDragStart(e) {
  if (!dragEnabled) { e.preventDefault(); return; }
  dragSource = this;
  this.classList.add('dragging');
  e.dataTransfer.effectAllowed = 'move';
  e.dataTransfer.setData('text/plain', this.id);
}

function onDragEnd(e) {
  this.classList.remove('dragging');
  document.querySelectorAll('.tt-cell.drag-over').forEach(c => c.classList.remove('drag-over'));
  dragSource = null;
}

function onDragOver(e) {
  if (!dragEnabled || !dragSource || this === dragSource) return;
  e.preventDefault();
  e.dataTransfer.dropEffect = 'move';
  this.classList.add('drag-over');
}

function onDragLeave(e) {
  this.classList.remove('drag-over');
}

async function onDrop(e) {
  e.preventDefault();
  this.classList.remove('drag-over');

  if (!dragSource || dragSource === this) return;

  const src = dragSource;
  const dst = this;

  // Grab attributes
  const year    = src.dataset.year;
  const section = src.dataset.section;
  const fromDay  = src.dataset.day;
  const fromSlot = parseInt(src.dataset.slot);
  const toDay    = dst.dataset.day;
  const toSlot   = parseInt(dst.dataset.slot);

  if (!src.dataset.subjectId) {
    showToast('Source cell is empty.', 'error');
    return;
  }

  // Optimistic update — swap DOM content
  const srcHTML  = src.innerHTML;
  const dstHTML  = dst.innerHTML;
  const srcClass = [...src.classList];
  const dstClass = [...dst.classList];

  swapCellContent(src, dst);

  // Call API
  try {
    const res = await fetch('/api/update-slot', {
      method: 'PUT',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({
        year, section,
        from_day: fromDay, from_slot: fromSlot,
        to_day: toDay,     to_slot: toSlot,
      }),
    });

    const data = await res.json();

    if (!data.valid) {
      // Revert
      src.innerHTML = srcHTML;
      dst.innerHTML = dstHTML;
      restoreClasses(src, srcClass);
      restoreClasses(dst, dstClass);

      const msg = data.conflicts.join('\n');
      showToast('❌ Move rejected:\n' + msg, 'error');
    } else {
      showToast('✅ Slot updated successfully!', 'success');
      // Update data attributes for future drags
      swapDataAttrs(src, dst);
      // Push to undo stack
      undoStack.push({src, dst, srcHTML, dstHTML, srcClass, dstClass});
      if (undoStack.length > 10) undoStack.shift();
    }
  } catch (err) {
    // Revert on network error
    src.innerHTML = srcHTML;
    dst.innerHTML = dstHTML;
    restoreClasses(src, srcClass);
    restoreClasses(dst, dstClass);
    showToast('Network error during move.', 'error');
  }
}

/* ── DOM helpers ─────────────────────────────────────────── */
function swapCellContent(a, b) {
  const tmp = a.innerHTML;
  a.innerHTML = b.innerHTML;
  b.innerHTML = tmp;

  // Swap cell classes (empty vs filled)
  const aIsEmpty = a.classList.contains('empty-cell');
  const bIsEmpty = b.classList.contains('empty-cell');
  if (aIsEmpty !== bIsEmpty) {
    if (aIsEmpty) { a.classList.remove('empty-cell'); b.classList.add('empty-cell'); }
    else          { b.classList.remove('empty-cell'); a.classList.add('empty-cell'); }
  }
  const aIsLab = a.classList.contains('lab-cell');
  const bIsLab = b.classList.contains('lab-cell');
  if (aIsLab !== bIsLab) {
    if (aIsLab) { a.classList.remove('lab-cell'); b.classList.add('lab-cell'); }
    else        { b.classList.remove('lab-cell'); a.classList.add('lab-cell'); }
  }
}

function swapDataAttrs(a, b) {
  const attrs = ['subjectId', 'teacherId', 'roomId', 'isLab'];
  attrs.forEach(attr => {
    const tmp = a.dataset[attr];
    a.dataset[attr] = b.dataset[attr] || '';
    b.dataset[attr] = tmp || '';
  });
  // Update draggable
  a.draggable = !!a.dataset.subjectId && dragEnabled;
  b.draggable = !!b.dataset.subjectId && dragEnabled;
}

function restoreClasses(el, classList) {
  el.className = classList.join(' ');
}

/* ── Keyboard undo ───────────────────────────────────────── */
document.addEventListener('keydown', async (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key === 'z' && undoStack.length > 0) {
    e.preventDefault();
    const last = undoStack.pop();
    // Swap back visually
    last.src.innerHTML = last.srcHTML;
    last.dst.innerHTML = last.dstHTML;
    restoreClasses(last.src, last.srcClass);
    restoreClasses(last.dst, last.dstClass);
    showToast('↩️ Undo successful', 'info');
  }
});
