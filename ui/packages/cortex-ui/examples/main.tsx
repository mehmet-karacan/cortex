import {createRoot} from 'react-dom/client';
import '@cortex/ui/styles.css';
import './preview.css';
import {CortexPreview} from './CortexPreview.js';
const root=document.getElementById('root');
if(root)createRoot(root).render(<CortexPreview/>);
