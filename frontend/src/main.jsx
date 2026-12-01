import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

// CSS 를 App 보다 먼저 들인다. 자산 CSS(realestate.css·stock.css)는 그 자산의 tabs.jsx 가 들이는데, App 을 먼저
// 들이면 자산 CSS 가 공통 CSS 앞에 깔려 같은 특이도의 규칙이 뒤집힌다(Vite 는 import 순서대로 붙인다).
import './styles/tokens.css'
import './styles/base.css'
import './styles/components.css'
import App from './App'

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
