import { useState, useEffect } from 'react'
import './App.css'
import TodoInput from './components/TodoInput'
import TodoCard from './components/TodoCard'
import EmptyState from './components/EmptyState'
import { supabase } from './lib/supabase'

export default function App() {
  const [todos, setTodos] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  useEffect(() => {
    fetchTodos()
  }, [])

  async function fetchTodos() {
    const { data, error } = await supabase
      .from('todos')
      .select('*')
      .order('position', { ascending: true })

    if (error) {
      setError('할 일 목록을 불러오지 못했어요.')
    } else {
      setTodos(data)
    }
    setLoading(false)
  }

  async function addTodo(text) {
    const minPosition = todos.length > 0 ? Math.min(...todos.map(t => t.position)) : 1
    const newPosition = minPosition - 1

    const { data, error } = await supabase
      .from('todos')
      .insert({ text, completed: false, position: newPosition })
      .select()
      .single()

    if (!error) setTodos(prev => [data, ...prev])
  }

  async function toggleTodo(id) {
    const todo = todos.find(t => t.id === id)
    const { error } = await supabase
      .from('todos')
      .update({ completed: !todo.completed })
      .eq('id', id)

    if (!error) {
      setTodos(prev =>
        prev.map(t => t.id === id ? { ...t, completed: !t.completed } : t)
      )
    }
  }

  async function deleteTodo(id) {
    const { error } = await supabase
      .from('todos')
      .delete()
      .eq('id', id)

    if (!error) setTodos(prev => prev.filter(t => t.id !== id))
  }

  async function reorderTodos(fromIndex, toIndex) {
    const next = [...todos]
    const [moved] = next.splice(fromIndex, 1)
    next.splice(toIndex, 0, moved)

    setTodos(next)

    await Promise.all(
      next.map((todo, index) =>
        supabase.from('todos').update({ position: index }).eq('id', todo.id)
      )
    )
  }

  if (loading) {
    return (
      <div className="app">
        <div className="app__body" style={{ textAlign: 'center', paddingTop: '3rem', color: 'var(--color-text-muted)' }}>
          불러오는 중...
        </div>
      </div>
    )
  }

  if (error) {
    return (
      <div className="app">
        <div className="app__body" style={{ textAlign: 'center', paddingTop: '3rem', color: 'var(--color-danger)' }}>
          {error}
        </div>
      </div>
    )
  }

  return (
    <div className="app">
      <header className="app__header">
        <h1 className="app__title">📝 Todo App</h1>
      </header>
      <div className="app__body">
        <TodoInput onAdd={addTodo} />
        {todos.length === 0 ? (
          <EmptyState />
        ) : (
          <ul className="todo-list">
            {todos.map((todo, index) => (
              <TodoCard
                key={todo.id}
                todo={todo}
                index={index}
                onToggle={toggleTodo}
                onDelete={deleteTodo}
                onReorder={reorderTodos}
              />
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}
