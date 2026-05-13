import { useState, useRef } from 'react'

export default function TodoInput({ onAdd }) {
  const [value, setValue] = useState('')
  const [error, setError] = useState(false)
  const inputRef = useRef(null)

  function handleSubmit() {
    if (!value.trim()) {
      setError(true)
      inputRef.current?.focus()
      setTimeout(() => setError(false), 600)
      return
    }
    onAdd(value.trim())
    setValue('')
    inputRef.current?.focus()
  }

  function handleKeyDown(e) {
    if (e.key === 'Enter') handleSubmit()
  }

  return (
    <div className={`todo-input-wrap${error ? ' todo-input-wrap--error' : ''}`}>
      <input
        ref={inputRef}
        className="todo-input"
        type="text"
        placeholder="오늘 할 일을 입력하세요..."
        value={value}
        onChange={e => setValue(e.target.value)}
        onKeyDown={handleKeyDown}
        autoFocus
        maxLength={100}
      />
      <button
        className="btn-primary"
        onClick={handleSubmit}
        disabled={!value.trim()}
        type="button"
      >
        + 추가
      </button>
    </div>
  )
}
