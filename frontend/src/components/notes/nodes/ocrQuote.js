/*
 * ocrQuote — Zitatblock aus einer Beleg-Markierung. Atom-Block; der
 * übernommene OCR-Text und der Anker (Seite/BBox) liegen in Attributen. In M4
 * wird der Anker aus einer echten Konva-Markierung befüllt und klickbar.
 */
import { Node, mergeAttributes, VueNodeViewRenderer } from '@tiptap/vue-3';
import OcrQuoteView from './OcrQuoteView.vue';

export const OcrQuote = Node.create({
  name: 'ocrQuote',
  priority: 110,
  group: 'block',
  atom: true,
  selectable: false,
  draggable: false,

  addAttributes() {
    return {
      text: { default: '' },
      ownNote: { default: '', parseHTML: element => element.getAttribute('data-own-note') || '', renderHTML: attrs => attrs.ownNote ? { 'data-own-note': attrs.ownNote } : {} },
      ownNoteExpanded: {
        default: false,
        parseHTML: element => element.getAttribute('data-own-note-expanded') === 'true',
        renderHTML: attrs => attrs.ownNoteExpanded ? { 'data-own-note-expanded': 'true' } : {},
      },
      docId: { default: null },
      docTitle: { default: '' },
      page: { default: null },
      // Anker aus der Markierung (Seite + Bounding-Box); in M1 leer.
      bbox: { default: null },
      // Normalisierte Auswahl-Rechtecke der PDF-Textstelle (Format der
      // PdfPreview-Textauswahl). Erlaubt den Rücksprung exakt zur Stelle.
      rects: { default: null, rendered: false },
      // Herkunft, wenn nicht aus einer Markierung: 'fact' = aus den Dossier-Fakten übernommen.
      origin: { default: null, rendered: false },
    };
  },

  parseHTML() {
    return [{ tag: 'blockquote[data-ocr-quote]' }];
  },

  renderHTML({ HTMLAttributes }) {
    return ['blockquote', mergeAttributes({ 'data-ocr-quote': '' }, HTMLAttributes), HTMLAttributes.text || ''];
  },

  addNodeView() {
    return VueNodeViewRenderer(OcrQuoteView, {
      // Zitattext nutzt die native Textauswahl; die Box ist keine Blockauswahl.
      stopEvent: () => true,
    });
  },

  addCommands() {
    return {
      insertOcrQuote: (attrs) => ({ chain }) =>
        chain().insertContent({ type: this.name, attrs }).run(),
    };
  },
});

export default OcrQuote;
