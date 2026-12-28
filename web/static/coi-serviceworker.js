/* coi-serviceworker.js —— 静态托管（GitHub Pages / 普通 http.server）下的跨源隔离 Service Worker。
 *
 * 作用：给同源 GET 响应补上
 *   Cross-Origin-Opener-Policy: same-origin
 *   Cross-Origin-Embedder-Policy: require-corp
 *   Cross-Origin-Resource-Policy: cross-origin
 * 从而让页面进入 crossOriginIsolated，启用 SharedArrayBuffer（实时对局 SAB 输入）。
 * GitHub Pages 无法自定义响应头，因此由本 SW 在浏览器端补头。
 *
 * 使用（由 docs/index.html 的 <head> 引导；首次加载注册 → 自动 reload 一次 → 第二次加载即隔离）：
 *   <script>
 *   (function(){
 *     if (location.protocol === 'file:') return;
 *     if (!crossOriginIsolated && 'serviceWorker' in navigator) {
 *       navigator.serviceWorker.register('./coi-serviceworker.js').then(function(){
 *         return navigator.serviceWorker.ready;
 *       }).then(function(){
 *         if (!sessionStorage.getItem('coi-reloaded')) {
 *           sessionStorage.setItem('coi-reloaded', '1');
 *           location.reload();
 *         }
 *       }).catch(function(e){ console.warn('coi sw failed', e); });
 *     } else if (crossOriginIsolated) {
 *       try { sessionStorage.removeItem('coi-reloaded'); } catch(e) {}
 *     }
 *   })();
 *   </script>
 *
 * 注意：SW 不拦截非 GET、跨域、Range 请求；不缓存内容（仅补头）；失败时页面继续以普通模式运行，
 * 普通接口仍可用，仅实时对局会提示需要跨源隔离。首次加载（reload 前）crossOriginIsolated 仍为 false，
 * static_shim 对实时/训练/排位返回清晰的 503 提示，不会抛异常。
 */
const SW_VERSION = 'coi-sw/1.0';

self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (event) => event.waitUntil(self.clients.claim()));
self.addEventListener('message', (event) => {
  if (event.data && event.data.type === 'SKIP_WAITING') {
    try { self.skipWaiting(); } catch (e) {}
  }
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  // 只处理同源 GET，不碰 Range/跨域/非 GET
  if (req.method !== 'GET') return;
  if (req.cache === 'only-if-cached' && req.mode !== 'same-origin') return;
  let url;
  try { url = new URL(req.url); } catch (e) { return; }
  if (url.origin !== self.location.origin) return;
  if (req.headers.has('range')) return;
  // 不处理 service worker 脚本自身（让浏览器按标准流程更新/校验）
  if (url.pathname.endsWith('/coi-serviceworker.js')) return;
  event.respondWith(
    fetch(req).then((res) => {
      if (res.status === 0) return res; // opaque / 异常响应，原样返回
      const headers = new Headers(res.headers);
      headers.set('Cross-Origin-Opener-Policy', 'same-origin');
      headers.set('Cross-Origin-Embedder-Policy', 'require-corp');
      headers.set('Cross-Origin-Resource-Policy', 'cross-origin');
      // 304 等无 body 响应：body 为 null，构造安全
      return new Response(res.body, {
        status: res.status,
        statusText: res.statusText,
        headers,
      });
    }).catch(() => new Response('Offline: ' + SW_VERSION, {
      status: 503,
      headers: { 'Content-Type': 'text/plain; charset=utf-8' },
    }))
  );
});
