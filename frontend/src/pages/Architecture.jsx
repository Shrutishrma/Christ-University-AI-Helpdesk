import { useEffect, useState } from 'react'
import { api } from '../api'
import { Notice, PageHeader, Table } from '../components'

const RAG_FLOW = [
  ['Student question', 'The question typed in the chat.', 'Chat page'],
  ['React interface', 'Sends the question to the backend as JSON and shows the answer with its sources.', 'frontend/src'],
  ['FastAPI backend', 'Validates the request, runs retrieval and generation, and logs the result.', 'api.py'],
  ['Embedding model', 'EmbeddingGemma turns the question into a vector, locally through Ollama.', 'llm.py'],
  ['ChromaDB', 'Finds the passages with the smallest cosine distance to the question. Distant passages are dropped.', 'rag.py'],
  ['Retrieved context', 'Up to top-k passages. If none pass the threshold, the app refuses without calling a model.', 'rag.py'],
  ['Local language model', 'Llama 3.2, Qwen 2.5 or Gemma 3 through Ollama, or Gemma 3 with the LoRA adapter through Transformers.', 'llm.py, hf_runtime.py'],
  ['Generated answer', 'Returned with source document, page, passage and distance.', 'api.py'],
  ['SQLite monitoring', 'Question, answer, latency, retrieval data, automated scores, votes and errors are stored.', 'database.py, monitoring.py'],
]

const PEFT_FLOW = [
  ['University documents', 'The same knowledge base that retrieval uses.', 'data/knowledge_base'],
  ['Instruction dataset', 'Question, retrieved-style context and a grounded answer or the fixed refusal sentence. Test questions are kept out.', 'finetune/build_dataset.py'],
  ['Frozen Gemma 3 1B', 'Base weights are loaded and not updated.', 'finetune/train_lora.py'],
  ['LoRA training', 'Only small low-rank matrices added to the linear layers are trained, on the CPU.', 'finetune/train_lora.py'],
  ['Saved adapter', 'A few megabytes, stored separately from the base model.', 'finetune/adapter'],
  ['Hybrid LLM + RAG', 'At question time the adapter is applied to the base model and receives retrieved passages.', 'hf_runtime.py'],
  ['Before / after evaluation', 'Both variants answer the same held-out questions with the same context and settings.', 'monitoring.py, PEFT page'],
]

function Flow({ title, steps }) {
  const [open, setOpen] = useState(0)
  return (
    <>
      <h2>{title}</h2>
      <ol className="flow">
        {steps.map(([name], i) => (
          <li key={name}>
            <button className={open === i ? 'on' : ''} aria-pressed={open === i} onClick={() => setOpen(i)}>
              <small>{i + 1}</small>{name}
            </button>
          </li>
        ))}
      </ol>
      <div className="card" aria-live="polite">
        <strong>{steps[open][0]}</strong>
        <span>{steps[open][1]}</span>
        <span className="muted">Where: {steps[open][2]}</span>
      </div>
    </>
  )
}

export default function Architecture() {
  const [info, setInfo] = useState(null)
  useEffect(() => { api.models().then(setInfo).catch((e) => setInfo({ models: [], error: e.message })) }, [])
  return (
    <div className="page">
      <PageHeader title="Architecture">How a question becomes an answer, and how the fine-tuned adapter is produced. Select a step to read about it.</PageHeader>
      <Flow title="Answering a question (RAG)" steps={RAG_FLOW} />
      <Flow title="PEFT training and deployment" steps={PEFT_FLOW} />
      <h2>Installed model configurations</h2>
      <p className="muted">Read live from Ollama. Context length is the maximum the model supports.</p>
      {!info ? <p className="muted">Loading…</p> : info.error ? <Notice>{info.error}</Notice> : (
        <Table rows={info.models.map((m) => ({ ...m, id: m.tag }))} columns={[
          { key: 'name', title: 'Model' },
          { key: 'family', title: 'Architecture' },
          { key: 'parameters', title: 'Parameters', align: 'right', render: (m) => m.parameters?.toLocaleString() ?? '–' },
          { key: 'quantization', title: 'Quantization' },
          { key: 'context_length', title: 'Max context', align: 'right', render: (m) => m.context_length?.toLocaleString() ?? '–' },
          { key: 'layers', title: 'Layers', align: 'right' },
          { key: 'size_gb', title: 'Size (GB)', align: 'right' },
        ]} />
      )}
    </div>
  )
}
