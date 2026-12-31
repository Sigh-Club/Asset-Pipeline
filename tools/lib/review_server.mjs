// Shared plumbing for the isolated engine review/perf scripts: compile the review
// fixture bundle once and serve it with the game's public assets. Never touches
// frontend/dist or any shipped file.
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import webpack from '../../../Imperium-of-Ash/frontend/node_modules/webpack/lib/index.js';

export const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
export const gameRoot = path.resolve(repoRoot, '../Imperium-of-Ash/frontend');

/** Bundle tools/review/engine_scene.ts into `outDir/review.js` (plus lazy chunks). */
export async function buildReviewBundle(outDir) {
  const compiler = webpack({
    mode: 'development', devtool: false, context: gameRoot,
    entry: path.join(repoRoot, 'tools/review/engine_scene.ts'),
    output: { path: outDir, filename: 'review.js' },
    resolve: { extensions: ['.ts', '.js'], modules: [path.join(gameRoot, 'node_modules'), 'node_modules'] },
    module: { rules: [{ test: /\.ts$/, exclude: /node_modules/, use: [{
      loader: path.join(gameRoot, 'node_modules/ts-loader'), options: { transpileOnly: true,
        configFile: path.join(gameRoot, 'tsconfig.json'), compilerOptions: { module: 'esnext' } },
    }] }] },
    experiments: { topLevelAwait: true },
  });
  await new Promise((resolve, reject) => compiler.run((err, stats) => {
    fs.writeFileSync(path.join(outDir, 'build.log'), stats?.toString({colors: false}) ?? String(err));
    compiler.close(() => (err || stats.hasErrors() ? reject(err ?? Error('bundle failed; see build.log')) : resolve()));
  }));
}

/** Serve `outDir` at `/` and the game's public assets at `/assets/`. */
export async function startStaticServer(outDir, gamePublic = path.join(gameRoot, 'public')) {
  const server = http.createServer((req, res) => {
    const pathname = new URL(req.url, 'http://localhost').pathname;
    if (pathname === '/') {
      res.setHeader('Content-Type', 'text/html');
      res.end('<html><style>html,body{margin:0;width:100%;height:100%;overflow:hidden}</style><body><script src="/review.js"></script></body></html>');
      return;
    }
    const root = pathname.startsWith('/assets/') ? gamePublic : outDir;
    const file = path.resolve(root, '.' + decodeURIComponent(pathname));
    if (!file.startsWith(root + path.sep) || !fs.existsSync(file)) { res.writeHead(404); res.end(); return; }
    res.setHeader('Content-Type', file.endsWith('.js') ? 'text/javascript' : file.endsWith('.json') ? 'application/json' : 'application/octet-stream');
    fs.createReadStream(file).pipe(res);
  });
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  return { server, url: 'http://127.0.0.1:' + server.address().port };
}
