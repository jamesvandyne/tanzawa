import { Controller } from '@hotwired/stimulus'

// Shows a UTC publish date in the browser's local time, and writes the local time the author enters back as UTC.
export default class extends Controller {

  static get targets() {
      return ['local', 'utc', 'offset'];
  }

  connect () {
    this.showLocal()
  }

  showLocal () {
    this.localTarget.value = this.utcTarget.value ? this.toLocalInputValue(new Date(this.utcTarget.value)) : ''
    this.showOffset()
  }

  update () {
    this.utcTarget.value = this.localTarget.value ? new Date(this.localTarget.value).toISOString() : ''
    this.showOffset()
  }

  showOffset () {
    const date = this.localTarget.value ? new Date(this.localTarget.value) : new Date()
    // getTimezoneOffset is minutes behind UTC, so flip the sign.
    const minutes = -date.getTimezoneOffset()
    const sign = minutes < 0 ? '-' : '+'
    const hours = String(Math.floor(Math.abs(minutes) / 60)).padStart(2, '0')
    const remainder = String(Math.abs(minutes) % 60).padStart(2, '0')
    this.offsetTarget.textContent = `Your local time (UTC${sign}${hours}:${remainder}).`
  }

  toLocalInputValue (date) {
    const pad = (n) => String(n).padStart(2, '0')
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
  }
}
