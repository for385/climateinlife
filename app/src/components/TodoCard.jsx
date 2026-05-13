import { useState } from 'react'

export default function TodoCard({ todo, index, onToggle, onDelete, onReorder }) {
  const [isDragging, setIsDragging] = useState(false)
  const [isDragOver, setIsDragOver] = useState(false)
  const { id, text, completed } = todo

  function handleDragStart(e) {
    e.dataTransfer.effectAllowed = 'move'
    e.dataTransfer.setData('text/plain', String(index))
    // rAF으로 ghost image 캡처 후 투명도 적용
    requestAnimationFrame(() => setIsDragging(true))
  }

  function handleDragEnd() {
    setIsDragging(false)
    setIsDragOver(false)
  }

  function handleDragOver(e) {
    e.preventDefault()
    e.dataTransfer.dropEffect = 'move'
    if (!isDragOver) setIsDragOver(true)
  }

  function handleDragLeave(e) {
    if (!e.currentTarget.contains(e.relatedTarget)) {
      setIsDragOver(false)
    }
  }

  function handleDrop(e) {
    e.preventDefault()
    setIsDragOver(false)
    const fromIndex = parseInt(e.dataTransfer.getData('text/plain'), 10)
    if (fromIndex !== index) onReorder(fromIndex, index)
  }

  const cls = [
    'todo-card',
    completed  && 'todo-card--done',
    isDragging && 'todo-card--dragging',
    isDragOver && 'todo-card--drag-over',
  ].filter(Boolean).join(' ')

  return (
    <li
      className={cls}
      draggable
      onDragStart={handleDragStart}
      onDragEnd={handleDragEnd}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
    >
      <span className="todo-card__handle" aria-hidden="true" />

      <button
        className={`todo-card__checkbox${completed ? ' todo-card__checkbox--checked' : ''}`}
        onClick={() => onToggle(id)}
        type="button"
        aria-label={completed ? '완료 취소' : '완료로 표시'}
      >
        {completed && '✓'}
      </button>

      <span className={`todo-card__text${completed ? ' todo-card__text--done' : ''}`}>
        {text}
      </span>

      <button
        className="todo-card__delete"
        onClick={() => onDelete(id)}
        type="button"
        aria-label="삭제"
      >
        ✕
      </button>
    </li>
  )
}
