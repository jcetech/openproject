// The release adapter supplies the same Plugin and ButtonView as OPSourceCode.
function installLegacyFormatting(Plugin, ButtonView, editors) {
  const palette = { yellow: '#fdfd77', green: '#62f962', blue: '#72ccfd', pink: '#fc7899' };
  const styles = ['color', 'background-color', 'font-size', 'font-weight', 'font-style', 'text-decoration'];
  function valid(key, value) {
    if (!value || !CSS.supports(key, value)) return false;
    if (key.endsWith('color')) return /^(#[\da-f]{3,8}|[a-z]+|(?:rgb|hsl)a?\([\d.,% /+-]+\))$/i.test(value);
    if (key === 'font-size') return /^\d*\.?\d+(pt|px|em|rem|%)$/.test(value);
    return /^(normal|bold|[1-9]00|italic|underline|line-through)$/.test(value);
  }

  class LegacyFormatting extends Plugin {
    static get pluginName() { return 'LegacyFormatting'; }
    init() {
      const editor = this.editor;
      const conversion = editor.conversion;
      // A focus/blur or source toggle is not an edit. Keep the original Markdown
      // until the model actually changes, including after undo.
      let original, canonical;
      const data = editor.data;
      const remember = (event, args) => {
        const input = args[0];
        const raw = typeof input === 'string' ? input : input?.main;
        original = undefined;
        if (typeof raw === 'string' && /<(?:span|mark|u|input)\b/i.test(raw)) {
          canonical = data.get({ trim: 'none' });
          original = raw;
        }
      };
      data.on('set', remember, { priority: 'lowest' });
      data.on('init', remember, { priority: 'lowest' });
      data.on('get', event => {
        if (original !== undefined && event.return === canonical) event.return = original;
      }, { priority: 'lowest' });
      function register(key, view, read, write) {
        editor.model.schema.extend('$text', { allowAttributes: key });
        conversion.for('upcast').elementToAttribute({ view, model: { key, value: read } });
        conversion.for('downcast').attributeToElement({ model: key, view: write });
      }
      register('legacyUnderline', 'u', () => true, (_, { writer }) => writer.createAttributeElement('u'));
      register('legacyMark', { name: 'mark', classes: /^marker-(yellow|green|blue|pink)$/ },
        node => Array.from(node.getClassNames()).find(c => /^marker-(yellow|green|blue|pink)$/.test(c))?.slice(7),
        (value, { writer }) => writer.createAttributeElement('mark',
          { class: 'marker-' + value, style: 'background-color:' + palette[value] }));
      for (const key of styles) {
        register('legacy-' + key, { name: 'span', styles: { [key]: /.+/ } },
          node => valid(key, node.getStyle(key)) ? node.getStyle(key) : null,
          (value, { writer }) => writer.createAttributeElement('span', { style: key + ':' + value }));
      }
      // OP macros are empty elements. Prefer native converters. Preserve only
      // the documented attributes when that macro plugin is unavailable.
      editor.model.schema.register('legacyMacro', { inheritAllFrom: '$inlineObject', allowAttributes: ['legacyAttrs'] });
      conversion.for('upcast').elementToElement({
        view: 'macro', converterPriority: 'low',
        model: (node, { writer }) => {
          if (Array.from(node.getChildren()).some(c => !c.is('$text') || c.data.trim())) return null;
          const attrs = {};
          for (const [name, value] of node.getAttributes()) {
            if (/^(class|data-(type|classes|page|include-parent|macro-name|query-props|pull-request-id|pull-request-state))$/.test(name)) attrs[name] = value;
          }
          return writer.createElement('legacyMacro', { legacyAttrs: JSON.stringify(attrs) });
        }
      });
      conversion.for('dataDowncast').elementToElement({
        model: 'legacyMacro',
        view: (node, { writer }) => writer.createContainerElement('macro', JSON.parse(node.getAttribute('legacyAttrs')))
      });
      conversion.for('editingDowncast').elementToElement({
        model: 'legacyMacro',
        view: (node, { writer }) => {
          const attrs = JSON.parse(node.getAttribute('legacyAttrs'));
          return writer.createRawElement('span', { contenteditable: 'false' }, el => {
            el.textContent = '[' + (attrs['data-macro-name'] || attrs.class || 'macro') + ']';
          });
        }
      });

      // Preserve text properties before PasteFromOffice strips Word's inline
      // definitions. Let the built-in plugin continue handling lists and tables.
      editor.editing.view.document.on('clipboardInput', (_, data) => {
        if (typeof data.content !== 'string' || data.method !== 'paste') return;
        const html = data.dataTransfer.getData('text/html');
        if (!/MsoNormal|mso-|urn:schemas-microsoft|Microsoft (Word|Excel)/i.test(html)) return;
        const template = document.createElement('template');
        template.innerHTML = data.content;
        const fragment = template.content;
        for (const node of fragment.querySelectorAll('p,li,td,th,b,i,strong,em,u,a,font')) {
          const span = document.createElement('span');
          for (const key of ['color','background-color','font-size']) {
            const v = node.style.getPropertyValue(key) || (key === 'color' && node.localName === 'font' && node.getAttribute('color'));
            if (valid(key, v)) span.style.setProperty(key, v);
          }
          if (!span.style.length) continue;
          const filter = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
          const texts = [];
          while (filter.nextNode()) {
            const t = filter.currentNode;
            if (t.data.trim() && !t.parentElement.closest('script,style,code,pre')) texts.push(t);
          }
          for (const t of texts) {
            const wrapper = span.cloneNode(false);
            for (let p = t.parentElement; p && p !== node; p = p.parentElement) {
              for (const key of [...wrapper.style]) if (p.style.getPropertyValue(key)) wrapper.style.removeProperty(key);
            }
            if (wrapper.style.length) {
              t.replaceWith(wrapper);
              wrapper.append(t);
            }
          }
        }
        data.content = template.innerHTML;
      }, { priority: 'normal' });
      const selection = editor.model.document.selection;
      function button(name, label, key, value) {
        editor.ui.componentFactory.add(name, locale => {
          const b = new ButtonView(locale);
          b.set({ label, withText: true, tooltip: true, isToggleable: true });
          const update = () => {
            b.isOn = selection.hasAttribute(key);
            b.isEnabled = !editor.isReadOnly && editor.model.schema.checkAttributeInSelection(selection, key);
          };
          b.listenTo(editor.model.document, 'change', update);
          b.listenTo(editor, 'change:isReadOnly', update);
          update();
          b.on('execute', () => {
            const next = typeof value === 'function' ? value(selection.getAttribute(key)) :
              (selection.hasAttribute(key) ? null : value);
            if (next === undefined) return;
            editor.model.change(writer => {
              if (selection.isCollapsed) {
                if (next) writer.setSelectionAttribute(key, next);
                else writer.removeSelectionAttribute(key);
              } else {
                for (const range of editor.model.schema.getValidRanges(selection.getRanges(), key)) {
                  if (next) writer.setAttribute(key, next, range);
                  else writer.removeAttribute(key, range);
                }
              }
            });
            editor.editing.view.focus();
          });
          return b;
        });
      }
      button('legacyUnderline', 'U', 'legacyUnderline', true);
      button('legacyMark', '高亮', 'legacyMark', 'yellow');
      for (const [key, label, example] of [['color', '字色', '#c00000'], ['font-size', '字号', '14pt'], ['background-color', '底色', '#ffff00']]) {
        button('legacy-' + key, label, 'legacy-' + key, current => {
          const v = window.prompt(label + '（清空可移除）', current || example)?.trim();
          if (v === undefined || v === '' || valid(key, v)) return v;
          window.alert('格式不正确，例如 ' + example);
          return undefined;
        });
      }
    }
  }
  for (const Editor of editors) {
    Editor.builtinPlugins = [...Editor.builtinPlugins, LegacyFormatting];
    const items = Editor.defaultConfig.toolbar.items;
    items.splice(items.indexOf('italic') + 1, 0, 'legacyUnderline', 'legacyMark', 'legacy-color', 'legacy-background-color', 'legacy-font-size');
  }
}

function keepLegacyInline(service) {
  service.addRule('legacyInline', {
    filter: node => node.nodeName === 'U' || (node.nodeName === 'SPAN' && node.hasAttribute('style')) ||
      (node.nodeName === 'MARK' && node.className.startsWith('marker-')),
    replacement: (content, node) => {
      const shell = node.cloneNode(false);
      const tag = node.nodeName.toLowerCase();
      return shell.outerHTML.slice(0, -(tag.length + 3)) + content + '</' + tag + '>';
    }
  });
}
