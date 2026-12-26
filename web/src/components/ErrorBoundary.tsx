import { Component, type ReactNode } from 'react'

/** Çizim sırasında çıkan beklenmedik hatada boş ekran yerine ne yapılacağını söyler. Sorular ve cevaplar sunucudadır, kaybolmaz. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  override state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  override render() {
    if (!this.state.failed) return this.props.children
    return (
      <main className="giris">
        <h1>Ekran gösterilemedi</h1>
        <p role="alert">Beklenmedik bir hata oldu. Soruların ve belgelerin kayıtlı, sayfayı yenileyince geri gelir.</p>
        <button type="button" className="dugme" onClick={() => location.reload()}>Sayfayı yenile</button>
      </main>
    )
  }
}
