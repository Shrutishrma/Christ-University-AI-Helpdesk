// Saved conversations. They live in this browser's storage, so they survive "New chat" and page reloads.
import { useEffect, useState } from 'react'

const KEY = 'helpdesk-chats'
const LIMIT = 30  // oldest chats are dropped so the browser storage does not fill up

const load = () => {
  try { return JSON.parse(localStorage.getItem(KEY)) ?? [] } catch { return [] }
}

export function useChatHistory() {
  const [chats, setChats] = useState(load)  // newest first: { id, messages }
  const [currentId, setCurrentId] = useState(() => chats[0]?.id ?? Date.now())

  useEffect(() => {
    try { localStorage.setItem(KEY, JSON.stringify(chats, (key, value) => (key === 'fresh' ? undefined : value))) }
    catch { /* storage blocked or full: chats last until the page is closed */ }
  }, [chats])

  const messages = chats.find((c) => c.id === currentId)?.messages ?? []

  // Bound to the chat shown now, so a late reply still lands in the chat that asked for it.
  const setMessages = (update) => setChats((all) => {
    const old = all.find((c) => c.id === currentId)
    const next = update(old?.messages ?? [])
    if (old) return all.map((c) => (c.id === currentId ? { ...c, messages: next } : c))
    return [{ id: currentId, messages: next }, ...all].slice(0, LIMIT)
  })

  const startChat = () => setCurrentId(Date.now())
  const removeChat = (id) => {
    setChats((all) => all.filter((c) => c.id !== id))
    if (id === currentId) startChat()
  }
  const list = chats.map((c) => ({ id: c.id, title: c.messages[0]?.content ?? 'Chat' }))

  return { list, currentId, messages, setMessages, openChat: setCurrentId, startChat, removeChat }
}
