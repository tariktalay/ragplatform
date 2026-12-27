import { readFileSync } from 'node:fs'
import { expect, type Page, test } from '@playwright/test'

const PASSWORD = 'deneme-parolasi-1' // yalnızca test veritabanında
const K = 'Karayel_Tedarik_Sozlesmesi.pdf'
const P = 'Poyraz_Tedarik_Sozlesmesi.pdf'

async function login(page: Page, username = 'ayse') {
  await page.goto('/')
  await page.getByLabel('Kullanıcı adı').fill(username)
  await page.getByLabel('Parola').fill(PASSWORD)
  await page.getByRole('button', { name: 'Giriş yap' }).click()
  await expect(page.getByRole('heading', { name: 'Belgelerine sor' })).toBeVisible()
}
const box = (page: Page) => page.getByRole('combobox', { name: 'Sorun' })
const answer = (page: Page) => page.locator('.mesaj').last().locator('.cevap')

async function attach(page: Page, name: string) {
  await box(page).pressSequentially(`#${name.slice(0, 5).toLowerCase()}`)
  await page.getByRole('option', { name }).click()
  await expect(added(page)).toContainText(name)
}
/** Kutudaki henüz gönderilmemiş ekler, sorunun üstündeki ekler ve sohbetin bütün belgeleri. */
const added = (page: Page) => page.getByRole('list', { name: 'Eklenecek belgeler' })
const sent = (page: Page) => page.locator('.mesaj').last().getByRole('list', { name: 'Soruyla eklenen belgeler' })
async function inChat(page: Page) {
  await page.getByRole('button', { name: /^Sohbette/ }).click()
  return page.getByRole('list', { name: 'Sohbetteki belgeler' })
}
async function ask(page: Page, question: string) {
  await box(page).fill(question)
  await box(page).press('Enter')
}

/** Kısa, metinli bir PDF. */
function pdf(text: string): Buffer {
  const stream = `BT /F1 14 Tf 60 760 Td (${text}) Tj ET`
  const objects = ['<</Type/Catalog/Pages 2 0 R>>', '<</Type/Pages/Kids[3 0 R]/Count 1>>',
    '<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>',
    `<</Length ${Buffer.byteLength(stream, 'latin1')}>>stream\n${stream}\nendstream`,
    '<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>']
  let out = '%PDF-1.4\n'
  const offsets = objects.map((o, i) => { const at = out.length; out += `${i + 1} 0 obj${o}endobj\n`; return at })
  const xref = out.length
  out += `xref\n0 6\n0000000000 65535 f \n${offsets.map((o) => `${String(o).padStart(10, '0')} 00000 n \n`).join('')}trailer<</Size 6/Root 1 0 R>>\nstartxref\n${xref}\n%%EOF`
  return Buffer.from(out, 'latin1')
}

test('yanlış parola anlaşılır hata verir', async ({ page }) => {
  await page.goto('/belgelerim')
  await page.getByLabel('Kullanıcı adı').fill('ayse')
  await page.getByLabel('Parola').fill('yanlış')
  await page.getByRole('button', { name: 'Giriş yap' }).click()
  await expect(page.getByRole('alert')).toHaveText('Kullanıcı adı ya da parola yanlış.')
})

test('ismini iki alana yazan girer', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByText('adınızı yazarak giriş yapabilirsiniz')).toBeVisible()
  await page.getByLabel('Kullanıcı adı').fill('Tarık')
  await page.getByLabel('Parola').fill('Tarık')
  await page.getByRole('button', { name: 'Giriş yap' }).click()
  await expect(page.getByRole('heading', { name: 'Belgelerine sor' })).toBeVisible()
  await expect(page.getByText('Tarık').first()).toBeVisible()
})

test('# ile belge seçilir, cevap doğru sayfanın görüntüsünü açar', async ({ page }) => {
  await login(page)
  await attach(page, K)
  await expect(box(page)).toHaveValue('')
  await ask(page, 'Teslim süresi kaç gün?')
  await expect(answer(page)).toContainText('30 gün içinde teslim edilir')
  await page.getByRole('button', { name: `Kaynak 1: ${K}, sayfa 2` }).click()
  const panel = page.getByRole('complementary', { name: 'Kaynak sayfa' })
  await expect(panel).toContainText('Sayfa 2')
  await expect(panel.getByRole('blockquote')).toContainText('sipariş onayından itibaren 30 gün')
  const image = panel.getByRole('img')
  await expect.poll(() => image.evaluate((i: HTMLImageElement) => i.naturalWidth)).toBeGreaterThan(500)
  // İşaret, sayfada Madde 6.2'nin durduğu yerdedir: üst yarıda, sayfa genişliğince.
  const [mark, sheet] = [await panel.locator('.isaret').first().boundingBox(), await image.boundingBox()]
  const top = (mark!.y - sheet!.y) / sheet!.height
  expect(top).toBeGreaterThan(0.05)
  expect(top).toBeLessThan(0.4)
  await page.keyboard.press('Escape')
  await expect(panel).toBeHidden()
})

test('sohbet yenilenince ve menüden açılınca aynı cevapla gelir', async ({ page }) => {
  await login(page)
  await attach(page, K)
  await ask(page, 'Garanti ne kadar sürüyor?')
  await expect(answer(page)).toContainText('24 ay garantilidir')
  await page.reload()
  await expect(answer(page)).toContainText('24 ay garantilidir')
  await expect(sent(page)).toHaveText(K)
  await expect(added(page)).toBeHidden()
  await page.getByText(/^Hızlı cevap, \d+ saniye$/).click()
  await expect(answer(page)).toContainText('1 bilgi kaynağıyla doğrulandı')
  await page.getByRole('button', { name: 'Yeni sohbet' }).click()
  await expect(page.getByRole('heading', { name: 'Belgelerine sor' })).toBeVisible()
  await page.getByRole('navigation').getByRole('button', { name: 'Garanti ne kadar sürüyor?' }).first().click()
  await expect(answer(page)).toContainText('24 ay garantilidir')
})

test('ek gönderilince sorunun üstüne geçer, belge sonraki sorularda da kullanılır ve listeden çıkarılır', async ({ page }) => {
  await login(page)
  await attach(page, K)
  await ask(page, 'Garanti var mı?')
  await expect(sent(page)).toHaveText(K)
  await expect(added(page)).toBeHidden()
  await expect(answer(page)).toContainText('24 ay garantilidir')
  await ask(page, 'Teslim süresi kaç gün?')
  await expect(answer(page)).toContainText('30 gün içinde teslim edilir')
  await expect(sent(page)).toBeHidden()
  await expect(page.getByText('Sohbetteki belgede aranır, hızlı cevap')).toBeVisible()
  await attach(page, P)
  await expect(added(page)).not.toContainText(K)
  await page.reload()  // gönderilmemiş ek kutuda, gönderilmiş olan sorusunda kalır
  await expect(added(page)).toHaveText(P)
  await expect(page.locator('.mesaj').first().getByRole('list', { name: 'Soruyla eklenen belgeler' })).toHaveText(K)
  const list = await inChat(page)
  await expect(list.getByRole('listitem')).toHaveCount(2)
  await list.getByRole('button', { name: `${K} belgesini sohbetten çıkar` }).click()
  await expect(list).toHaveText(P)
  await page.keyboard.press('Escape')
  await page.getByRole('switch', { name: 'Derin araştırma' }).click()
  await expect(page.getByRole('button', { name: 'Sohbette 1 belge' })).toBeVisible()
})

test('soru düzenlenirken, vazgeçilince ve durdurulunca eki de onunla gelir gider', async ({ page }) => {
  await login(page)
  await attach(page, K)
  await ask(page, 'Teslim için bekle ve cevapla')
  await expect(answer(page)).toContainText('Cevap yazılıyor')
  await expect(added(page)).toBeHidden()
  await page.keyboard.press('Escape')
  await expect(added(page)).toHaveText(K)
  await ask(page, 'Garanti var mı?')
  await expect(answer(page)).toContainText('24 ay')
  await box(page).press('ArrowUp')
  await expect(added(page)).toHaveText(K)
  await page.getByRole('button', { name: 'Vazgeç' }).click()
  await expect(added(page)).toBeHidden()
  await box(page).press('ArrowUp')
  await ask(page, 'Teslim ne zaman?')
  await expect(answer(page)).toContainText('30 gün')
  await expect(sent(page)).toHaveText(K)
  await page.getByRole('button', { name: 'Yeniden dene' }).click()
  await expect(answer(page)).toContainText('30 gün')
  await expect(sent(page)).toHaveText(K)
  await expect(added(page)).toBeHidden()
})

test('eski sohbette hangi soruyla eklendiği bilinmeyen belge yalnızca listede görünür', async ({ page }) => {
  await login(page)
  await attach(page, K)
  await ask(page, 'Garanti var mı?')
  await expect(answer(page)).toContainText('24 ay')
  await page.route(/\/api\/chats\/[^/]+$/, async (route) => {
    const chat = await (await route.fetch()).json()
    for (const m of chat.messages) delete m.content.documents
    await route.fulfill({ json: chat })
  })
  await page.reload()
  await expect(answer(page)).toContainText('24 ay')
  await expect(added(page)).toBeHidden()
  await expect(await inChat(page)).toHaveText(K)
})

test('yüklenen belge hazır olunca sıradaki soru kendiliğinden sorulur', async ({ page }) => {
  await login(page, 'yeni')
  await page.getByLabel('Belge dosyası').setInputFiles({ name: 'Toplanti.pdf', mimeType: 'application/pdf', buffer: pdf('Toplam 12 adet par\xe7a kabul edildi.') })
  await ask(page, 'Kaç parça kabul edildi?') // yükleme bitmeden
  await expect(answer(page)).toContainText('Toplam 12 adet parça kabul edildi.', { timeout: 25_000 })
  await expect(box(page)).toHaveValue('')
  await expect(sent(page)).toHaveText('Toplanti.pdf')
  await expect(added(page)).toBeHidden()
})

test('yükleme sürerken gönderilen soru bekler, yazmaya devam edilirse gönderilmez', async ({ page }) => {
  await login(page, 'yeni')
  let release = () => {}
  const held = new Promise<void>((r) => { release = r })
  await page.route('**/api/documents*', async (route) => { if (route.request().method() === 'POST') await held; await route.continue() })
  await page.getByLabel('Belge dosyası').setInputFiles({ name: 'Kabul.pdf', mimeType: 'application/pdf', buffer: pdf('Toplam 7 adet par\xe7a kabul edildi.') })
  await ask(page, 'Kaç adet?')
  await expect(page.getByText('Belge yüklenince sorun kendiliğinden gönderilir')).toBeVisible()
  await expect(page.locator('.ek .donen')).toBeVisible()
  await expect(page.locator('.ne-olacak .donen')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Sor', exact: true })).toBeDisabled()
  await box(page).pressSequentially(' Emin misin?')
  await expect(page.getByText('Belge yüklenince sorun kendiliğinden gönderilir')).toBeHidden()
  release()
  await expect(page.getByRole('button', { name: 'Kabul.pdf belgesini sohbetten çıkar' })).toBeVisible()
  await expect(box(page)).toHaveValue('Kaç adet? Emin misin?')
  await expect(page.locator('.mesaj')).toHaveCount(0)
})

test('belge işlenirken sorulan soru dönen işaretle bekler', async ({ page }) => {
  await login(page, 'yeni')
  // Belge listesi "işleniyor" der, soru sırada bekler: işlemenin ne kadar sürdüğüne bağlı kalmadan görülsün.
  await page.route('**/api/documents', async (route) => {
    if (route.request().method() !== 'GET') return route.continue()
    const list = await (await route.fetch()).json()
    await route.fulfill({ json: list.map((d: { name: string }) => (d.name === 'Bekleyen.pdf' ? { ...d, status: 'processing' } : d)) })
  })
  await page.route('**/api/runs/*/events', (route) => route.fulfill({ contentType: 'text/event-stream', body: 'event: queued\ndata: {"reason":"documents"}\n\n' }))
  await page.getByLabel('Belge dosyası').setInputFiles({ name: 'Bekleyen.pdf', mimeType: 'application/pdf', buffer: pdf('Toplam 5 adet par\xe7a kabul edildi.') })
  await expect(added(page)).toContainText('İşleniyor')
  await expect(added(page).locator('.donen')).toBeVisible()
  await ask(page, 'Kaç adet?')
  await expect(answer(page).locator('.suruyor')).toHaveText('Bekleyen.pdf işleniyor, bitince sorun cevaplanacak')
  await expect(answer(page).getByRole('button', { name: 'Vazgeç' })).toBeVisible()
})

test('arama adımı nerede arandığını söyler', async ({ page }) => {
  await login(page)
  await attach(page, K)
  await page.route('**/api/runs/*/events', (route) => route.fulfill({ contentType: 'text/event-stream', body: 'id: 1\nevent: step\ndata: {"id":"search","state":"running"}\n\n' }))
  await ask(page, 'Garanti ne kadar sürüyor?')
  await expect(answer(page)).toContainText('Sohbete eklenen belgede aranıyor')
  await page.getByRole('button', { name: 'Yeni sohbet' }).click()
  await page.getByRole('switch', { name: 'Derin araştırma' }).click()
  await ask(page, 'Garanti ne kadar sürüyor?')
  await expect(answer(page)).toContainText('Tüm belgelerinde ve ortak belgelerde aranıyor')
})

test('ajan modu alıntılı karşılaştırma tablosu çıkarır', async ({ page }) => {
  await login(page)
  await attach(page, K)
  await attach(page, P)
  await page.getByRole('button', { name: 'Ajan modunu aç' }).click()
  await expect(page.getByRole('switch', { name: 'Ajan modu' })).toBeChecked()
  await ask(page, 'Bu iki sözleşmeyi karşılaştır')
  const row = (name: string) => page.getByRole('row', { name })
  await expect(row('Teslim süresi')).toContainText('30 gün')
  await expect(row('Teslim süresi')).toContainText('45 takvim günü')
  await expect(row('Garanti süresi')).toContainText('teslim tarihinden itibaren')
  await expect(row('Gizli hüküm').getByRole('cell', { name: 'Belgede yok' })).toHaveCount(2)
  await expect(page.getByRole('button', { name: `Kaynak 2: ${P}, sayfa 1` })).toBeVisible()
})

test('uzun cevap gelince görünüm sona atlamaz, sorunun başında kalır', async ({ page }) => {
  await page.setViewportSize({ width: 1000, height: 480 })
  await login(page)
  await attach(page, K)
  await attach(page, P)
  await page.getByRole('switch', { name: 'Ajan modu' }).click()
  await ask(page, 'Bu sözleşmelerin farklarını göster')
  await expect(answer(page).getByRole('table')).toBeVisible()
  await expect(page.locator('.akis').getByText('Bu sözleşmelerin farklarını göster')).toBeInViewport()
  await page.getByRole('button', { name: 'Son mesaja git' }).click()
  await expect(answer(page).getByRole('button', { name: 'Kopyala' })).toBeInViewport()
})

test('belgede olmayan bilgi uydurulmaz, en yakın bölüm ve öneri gösterilir', async ({ page }) => {
  await login(page)
  await attach(page, K)
  await ask(page, 'Yıllık izin devri kaç gün?')
  await expect(answer(page)).toContainText('Bu bilgi belgelerinde yok.')
  await expect(answer(page)).toContainText('En yakın bölümler (cevap değil)')
  await answer(page).getByRole('button', { name: 'Derin araştırma ile ara' }).click()
  await expect(answer(page)).toContainText('en fazla 10 iş günü sonraki yıla devredilir')
  await page.getByRole('button', { name: /^Kaynak 1: Izin_Yonetmeligi_2026/ }).click()
  await expect(page.getByRole('complementary', { name: 'Kaynak sayfa' })).toContainText('Ortak belge, Can Demir ekledi')
})

for (const [name, changes, expected] of [
  ['süre yetmediğinde', { incomplete: true }, ['Süre yetmedi, soru cevaplanamadı.', 'Bilgi belgelerinde olabilir']],
  ['yazılan cevap doğrulanamadığında', { dropped: 1 }, ['Doğrulanabilen bir cevap çıkmadı.', 'Bilgi belgelerinde olabilir']],
  ['belge hâlâ işlenirken', { pending_documents: ['Yeni.pdf'] }, ['Bu bilgi işlenmesi biten belgelerinde yok.', 'bakılmayan belgeler: Yeni.pdf']],
] as const) {
  test(`${name} "belgede yok" denmez`, async ({ page }) => {
    await login(page)
    await attach(page, K)
    await ask(page, 'Yıllık izin devri kaç gün?')
    await expect(answer(page)).toContainText('Bu bilgi belgelerinde yok.')
    await page.route(/\/api\/chats\/[^/]+$/, async (route) => {
      const reply = await route.fetch()
      const chat = await reply.json()
      Object.assign(chat.messages.at(-1).content, changes)
      await route.fulfill({ response: reply, json: chat })
    })
    await page.reload()
    for (const text of expected) await expect(answer(page)).toContainText(text)
    await expect(answer(page)).not.toContainText('Bu bilgi belgelerinde yok')
  })
}

test('Esc süren soruyu durdurur, soru kutuya döner', async ({ page }) => {
  await login(page)
  await attach(page, K)
  await ask(page, 'Teslim için bekle ve cevapla')
  await expect(answer(page)).toContainText('Cevap yazılıyor')
  await page.keyboard.press('Escape')
  await expect(box(page)).toHaveValue('Teslim için bekle ve cevapla')
  await expect(page.locator('.mesaj')).toHaveCount(0)
  await ask(page, 'Teslim süresi nedir?')
  await expect(answer(page)).toContainText('30 gün')
})

test('son soru düzenlenince eski cevabın yerine yenisi gelir', async ({ page }) => {
  await login(page)
  await attach(page, K)
  await ask(page, 'Garanti var mı?')
  await expect(answer(page)).toContainText('24 ay')
  await box(page).press('ArrowUp')
  await expect(box(page)).toHaveValue('Garanti var mı?')
  await ask(page, 'Teslim ne zaman?')
  await expect(answer(page)).toContainText('30 gün')
  await expect(page.locator('.mesaj')).toHaveCount(1)
  await page.reload()
  await expect(page.locator('.mesaj')).toHaveCount(1)
})

test('soru ve belge adındaki HTML metin olarak görünür', async ({ page }) => {
  await login(page)
  await attach(page, K)
  const hostile = '<img src=x onerror="document.title=1"> teslim süresi?'
  await ask(page, hostile)
  await expect(page.locator('.soru')).toContainText(hostile)
  await expect(answer(page)).toContainText('30 gün')
  await expect(page.locator('.akis img')).toHaveCount(0)
})

test('belgesiz sohbet: selama karşılık verir, soruda belge gerektiğini söyler, derin araştırmayla sürer', async ({ page }) => {
  await login(page)
  await ask(page, 'Merhaba!')
  await expect(answer(page)).toContainText('Yalnızca yüklediğin ya da seninle paylaşılan belgelerde yazanı söylerim')
  await expect(answer(page).locator('.adimlar')).toHaveCount(0) // aranmadı, gösterilecek adım yok
  await expect(answer(page).getByRole('button', { name: 'Derin araştırma ile ara' })).toHaveCount(0)
  await ask(page, 'Teslim süresi kaç gün?')
  await expect(answer(page)).toContainText('Yalnızca belgelere göre cevap verebiliyorum')
  await expect(answer(page)).not.toContainText('belgelerinde yok')
  await answer(page).getByRole('button', { name: 'Derin araştırma ile ara' }).click()
  await expect(answer(page)).toContainText('30 gün içinde teslim edilir')
  await page.reload()
  await expect(page.locator('.mesaj').first()).toContainText('Merhaba! Belgelerinle ilgili')
})

test('sohbet cevabı kopyalanınca görünen metin kopyalanır', async ({ page, context }) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write'])
  await login(page)
  await ask(page, 'Ne yapabilirsin?')
  await expect(answer(page)).toContainText('Ben belge asistanıyım')
  await answer(page).getByRole('button', { name: 'Kopyala' }).click()
  await expect.poll(() => page.evaluate(() => navigator.clipboard.readText())).toContain('Ben belge asistanıyım')
})

test('belge listesi: ekle, ara, ortağa taşı, kaldır', async ({ page }) => {
  await login(page, 'liste')
  await page.getByRole('button', { name: 'Belgelerim' }).click()
  await expect(page.getByText('Henüz belgen yok.')).toBeVisible()
  const input = page.getByLabel('Belge dosyası')
  await input.setInputFiles({ name: 'notlar.txt', mimeType: 'text/plain', buffer: Buffer.from('x') })
  await expect(page.getByRole('alert')).toContainText('yalnızca PDF, JPG ve PNG')
  await input.setInputFiles({ name: 'Plan.pdf', mimeType: 'application/pdf', buffer: pdf('Bakim plani her ayin ilk haftasinda yenilenir') })
  const row = page.getByRole('row', { name: 'Plan.pdf' })
  await expect(row).toContainText('Hazır', { timeout: 25_000 })
  await page.getByRole('searchbox', { name: 'Belge ara' }).fill('PLÂN')
  await expect(row).toBeVisible()
  await row.getByRole('button', { name: 'ortağa taşı' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Taşı' }).click()
  await expect(row).toHaveCount(0)
  await page.getByRole('button', { name: 'Ortak Belgeler' }).click()
  await expect(row).toContainText('Deniz Ak')
  await expect(page.getByRole('row', { name: 'Izin_Yonetmeligi_2026' }).getByRole('button', { name: 'kaldır' })).toHaveCount(0)
  await row.getByRole('button', { name: 'kaldır' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Kaldır' }).click()
  await expect(row).toHaveCount(0)
})

test('arama penceresi sohbeti ve belgeyi bulur', async ({ page }) => {
  await login(page)
  await page.keyboard.press('ControlOrMeta+k')
  await page.getByRole('searchbox', { name: 'Sohbet ve belge ara' }).fill('poyraz')
  await page.getByRole('dialog').getByRole('button', { name: P }).click()
  await expect(added(page)).toContainText(P)
})

test('dar ekranda yatay taşma yok ve menü açılıp kapanır', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await login(page)
  const fits = () => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)
  expect(await fits()).toBe(true)
  await attach(page, K)
  await attach(page, P)
  await page.getByRole('switch', { name: 'Ajan modu' }).click()
  await ask(page, 'Karşılaştır: çok-uzun-bir-sozcuk-'.padEnd(120, 'x'))
  await expect(page.getByRole('row', { name: 'Teslim süresi' })).toBeVisible()
  expect(await fits()).toBe(true)
  await expect(page.getByRole('status')).toHaveText('Cevap hazır') // ekran okuyucuya söylenir, ekranı kapatmaz
  expect((await page.getByRole('status').boundingBox())!.width).toBeLessThan(2)
  const second = (await page.getByRole('columnheader', { name: P }).boundingBox())!
  expect(second.x + second.width).toBeLessThanOrEqual(390) // iki belge yan yana sığar
  await page.getByRole('button', { name: /^Kaynak 1:/ }).click()
  expect(await fits()).toBe(true)
  await page.getByRole('button', { name: 'Kaynağı kapat' }).click()
  const list = (await (await inChat(page)).boundingBox())!
  expect(list.x).toBeGreaterThanOrEqual(0)
  expect(list.x + list.width).toBeLessThanOrEqual(390)
  expect(await fits()).toBe(true)
  await page.keyboard.press('Escape')
  await page.getByRole('button', { name: 'Menüyü göster' }).click()
  await page.getByRole('button', { name: 'Belgelerim' }).click()
  await expect(page.getByRole('row', { name: K })).toBeVisible()
  expect((await page.getByRole('rowheader', { name: K }).boundingBox())!.width).toBeGreaterThan(130) // ad harf harf bölünmez
  const remove = (await page.getByRole('button', { name: `${K} belgesini kaldır` }).boundingBox())!
  expect(remove.x + remove.width).toBeLessThanOrEqual(390)
  await expect(page.getByRole('navigation')).toBeHidden()
  expect(await fits()).toBe(true)
})

test('sayfa yalnızca kendi sunucusuna istek atar ve politika ihlali yoktur', async ({ page, baseURL }) => {
  const outside: string[] = []
  const problems: string[] = []
  page.on('request', (r) => { if (!r.url().startsWith(baseURL!)) outside.push(r.url()) })
  page.on('console', (m) => { if (m.type() === 'error' && !m.text().includes('401')) problems.push(m.text()) })
  page.on('pageerror', (e) => problems.push(e.message))
  const response = await page.goto('/')
  expect(response!.headers()['content-security-policy']).toContain("default-src 'none'")
  await login(page)
  await attach(page, K)
  await ask(page, 'Teslim süresi kaç gün?')
  await page.getByRole('button', { name: /^Kaynak 1:/ }).click()
  await expect(page.getByRole('complementary').getByRole('img')).toBeVisible()
  await expect(page.locator('.isaret').first()).toBeVisible()
  expect(outside).toEqual([])
  expect(problems).toEqual([])
  const conf = readFileSync('nginx.conf', 'utf8')
  expect(new Set(conf.match(/Content-Security-Policy "[^"]+"/g)).size).toBe(1) // iki yerdeki politika aynı kalır
})

test('listeye sığmayan belgenin sohbeti çalışmaya devam eder', async ({ page }) => {
  await login(page)
  await attach(page, K)
  await ask(page, 'Teslim süresi kaç gün?')
  await expect(answer(page)).toContainText('30 gün içinde teslim edilir')
  // Belge listesi sınırlıdır; sohbet kendi belgelerini listeden bağımsız bilir.
  await page.route('**/api/documents', (route) => (route.request().method() === 'GET' ? route.fulfill({ json: [] }) : route.continue()))
  await page.reload()
  await expect(await inChat(page)).toContainText(K)
  await page.keyboard.press('Escape')
  await ask(page, 'Garanti ne kadar sürüyor?')
  await expect(answer(page)).toContainText('24 ay garantilidir')
})

test('yeni eklenen belge kaydedilmeden soru gönderilmez', async ({ page }) => {
  await login(page)
  await attach(page, K)
  await ask(page, 'Teslim süresi kaç gün?')
  await expect(answer(page)).toContainText('30 gün içinde teslim edilir')
  const order: string[] = []
  await page.route('**/api/chats/*/documents', async (route) => { await new Promise((r) => setTimeout(r, 700)); await route.continue(); order.push('belge') })
  page.on('request', (r) => { if (r.url().endsWith('/questions')) order.push('soru') })
  await attach(page, P)
  await ask(page, 'Garanti ne kadar sürüyor?')
  await expect.poll(() => order).toEqual(['belge', 'soru'])
})

test('yazısız fotoğrafa sorulan soru resme bakılarak cevaplanır', async ({ page, context }) => {
  await page.setContent('<div style="width:300px;height:300px;margin:80px;border-radius:50%;background:#d22"></div>')
  const photo = await page.screenshot()
  await login(page)
  await page.locator('input[type=file]').setInputFiles({ name: 'Top.png', mimeType: 'image/png', buffer: photo })
  await expect(added(page)).toContainText('Top.png')
  await ask(page, 'Top ne renk?')
  await expect(answer(page)).toContainText('Top kırmızı.')
  await expect(answer(page)).not.toContainText('doğrulanmadı')
  await expect(answer(page)).not.toContainText('belgelerinde yok')
  await expect(answer(page)).not.toContainText('okunamayan belgeler')
  await answer(page).locator('summary').click()
  await expect(answer(page)).toContainText('Resme bakıldı: Top.png')
  await expect(answer(page)).not.toContainText('ilgili bölüm')  // yalnız resim varken belge araması yapılmaz
  await context.grantPermissions(['clipboard-read', 'clipboard-write'])
  await answer(page).getByRole('button', { name: 'Kopyala' }).click()
  await expect.poll(() => page.evaluate(() => navigator.clipboard.readText())).toBe('Top kırmızı.')
  await ask(page, 'Topun fiyatı kaç lira?')
  await expect(answer(page)).toContainText('Bu bilgi belgelerin')
})

test('okunamayan sayfalar listede ve cevapta söylenir', async ({ page }) => {
  await page.route('**/api/documents', async (route) => {
    if (route.request().method() !== 'GET') return route.continue()
    const list = await (await route.fetch()).json()
    await route.fulfill({ json: list.map((d: { name: string }) => ({ ...d, mine: true, shared: false, unread_pages: d.name === K ? 2 : 0 })) })
  })
  await login(page)
  await page.goto('/belgelerim')
  await expect(page.getByRole('row').filter({ hasText: K })).toContainText('2 sayfa okunamadı')
  await expect(page.getByRole('row').filter({ hasText: P })).not.toContainText('okunamadı')
})

test('çizim hatasında boş ekran yerine açıklama ve yenileme düğmesi çıkar', async ({ page }) => {
  await login(page)
  await page.route('**/api/documents', (route) => route.fulfill({ json: [null] })) // arayüzün beklemediği yanıt
  await page.goto('/belgelerim')
  await expect(page.getByRole('alert')).toContainText('Beklenmedik bir hata oldu')
  await page.unroute('**/api/documents')
  await page.getByRole('button', { name: 'Sayfayı yenile' }).click()
  await expect(page.getByRole('row').filter({ hasText: K })).toBeVisible()
})

test('dosya boyu sınırı sunucunun ayarından gelir', async ({ page }) => {
  await page.route('**/api/login', async (route) => {
    const response = await route.fetch()
    await route.fulfill({ response, json: { ...(await response.json()), max_file_mb: 1 } })
  })
  await login(page)
  await page.getByLabel('Belge dosyası').setInputFiles({ name: 'Buyuk.pdf', mimeType: 'application/pdf', buffer: Buffer.alloc(1024 * 1024 + 1) })
  await expect(page.getByText('Buyuk.pdf: dosya 1 MB sınırını aşıyor.').first()).toBeVisible()
})
