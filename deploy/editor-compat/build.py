"""Apply the OP 18.0.2 adapter to pristine image files, never a running container."""
from pathlib import Path
from hashlib import sha256
from subprocess import run
import sys

root = Path(sys.argv[1])
def source(name, digest):
    raw = (root / name).read_bytes()
    if sha256(raw).hexdigest() != digest:
        raise ValueError(f'Unsupported release file {name}')
    return raw.decode()

def change(text, before, after):
    if text.count(before) != 1:
        raise ValueError(before)
    return text.replace(before, after)

js = source('live.js', 'e65ac2ff64bc623c58db7f8d7e92ab1366e653a5b12b4935fe860b0e4cd2b1be')
rb = source('base.rb', 'e648d7a4b349fef58d235325e629c50478b455147ab94b53caec11bac89a4ebe')
plugin = Path(__file__).with_name('plugin.js').read_text()
js = change(js, 'r.turndown(t)', 'keepLegacyInline(r),r.turndown(t)')
js = change(js, 'export{jr as', '\n' + plugin + '\ninstallLegacyFormatting(v,V,[$r,jr]);\nexport{jr as')
rb = change(rb, 'base[:elements] + %w[macro mention]', 'base[:elements] | %w[macro mention u mark span input label]')
rb = change(rb, '# add styles to tables', '''"span" => %w[style],
            "mark" => %w[style],
            "input" => %w[type checked disabled],
            # add styles to tables''')
rb = change(rb, '          todo_list_transformer,', '          legacy_format_transformer,')
rb = change(rb, '      # Transformer to fix task lists', '''      def legacy_format_transformer
        colors = { "marker-yellow" => "#fdfd77", "marker-green" => "#62f962",
                   "marker-blue" => "#72ccfd", "marker-pink" => "#fc7899" }
        lambda do |env|
          node = env[:node]
          case env[:node_name]
          when "input"
            if node["type"] == "checkbox"
              node["disabled"] = "disabled"
            else
              node.unlink
            end
          when "mark"
            color = colors[node["class"]]
            node["style"] = "background-color: #{color}" if color
          end
        end
      end

      # Transformer to fix task lists''')
(root / 'ckeditor-BFnyEZut.js').write_text(js)
(root / 'sanitization_filter.rb').write_text(rb)

# Rails serves precompressed assets when negotiated by the browser.

run(['node', '-e', """
const fs = require('node:fs');
const z = require('node:zlib');
const file = process.argv[1];
const contents = fs.readFileSync(file);
fs.writeFileSync(file + '.gz', z.gzipSync(contents));
fs.writeFileSync(file + '.br', z.brotliCompressSync(contents));
""", str(root / 'ckeditor-BFnyEZut.js')], check=True)
