import React, { useState } from 'react'
import { Sparkles } from 'lucide-react'
import { Notice, PageHeader } from './components'

export function AssistantPage() {
  const [topic, setTopic] = useState('Compare suppliers')
  const guides = {
    'Compare suppliers': ['Review supplier performance', 'Compare the performance scores and lead times in Supplier Comparison. Check the risk level before selecting a supplier.'],
    'Review a quotation': ['Check quotation details', 'Review the item, quoted amount, date and status in Quotations. Confirm specifications and delivery terms with your team.'],
    'Assess supplier risk': ['Review risk indicators', 'Use Risk Detection to inspect the demo risk levels. Validate any concern with current supplier information before making a decision.'],
  }
  return <>
    <PageHeader eyebrow="INTELLIGENCE" title="AI procurement assistant" description="Explore the future assistant workspace and procurement guides." />
    <section className="panel padded"><div className="assistant-intro"><div className="upload-icon"><Sparkles size={24} /></div><div><h2>Procurement guidance</h2><p>Static demo guides are available while the AI connection is pending.</p></div></div>
      <div className="topic-list">{Object.keys(guides).map((t) => <button key={t} className={`topic ${topic === t ? 'selected' : ''}`} onClick={() => setTopic(t)}>{t}</button>)}</div>
      <div className="guide-box"><h3>{guides[topic][0]}</h3><p>{guides[topic][1]}</p></div>
      <Notice>No AI service is connected. These guides are prewritten demo content.</Notice>
    </section>
  </>
}

