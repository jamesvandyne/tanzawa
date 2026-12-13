import { Controller } from '@hotwired/stimulus'

const PREFIX = 'tanzawa:autosave'
// The copy that this tab last submitted, kept until we know whether the server saved it.
const SUBMITTED_KEY = `${PREFIX}:submitted`
const SAVE_DELAY = 500
const EXCERPT_LENGTH = 140

// Keeps a copy of the post in localStorage while it's being written, and offers to restore it if it was never saved.
//
// Each time the editor is opened it writes to a copy of its own, so ignoring an offer, or writing in two tabs, never
// overwrites an earlier copy. A copy is only deleted once the server confirms the save, or when the author discards it.
export default class extends Controller {

  static get targets () {
    return ['banner', 'time', 'excerpt']
  }

  static get values () {
    return { scope: String, bound: Boolean }
  }

  connect () {
    this.form = document.getElementById('entry')
    this.key = this.newKey()

    const submittedKey = this.takeSubmittedKey()
    if (submittedKey && document.querySelector('.entry-saved')) {
      this.remove(submittedKey)
    } else if (submittedKey && this.boundValue) {
      // The server rejected the post and sent it back to be corrected, so carry on with the same copy.
      this.key = submittedKey
    }

    this.lastSaved = this.serialize()
    this.onChange = (event) => {
      if (event.target.form === this.form || this.form.contains(event.target)) this.scheduleSave()
    }
    this.onSubmit = (event) => {
      if (event.target === this.form) this.submit()
    }
    this.onHide = () => this.save()
    // Some fields are outside of the form element, so listen on the document.
    for (const name of ['input', 'change', 'trix-change']) document.addEventListener(name, this.onChange)
    document.addEventListener('submit', this.onSubmit)
    document.addEventListener('visibilitychange', this.onHide)
    window.addEventListener('pagehide', this.onHide)

    this.offerNext()
  }

  disconnect () {
    clearTimeout(this.timer)
    for (const name of ['input', 'change', 'trix-change']) document.removeEventListener(name, this.onChange)
    document.removeEventListener('submit', this.onSubmit)
    document.removeEventListener('visibilitychange', this.onHide)
    window.removeEventListener('pagehide', this.onHide)
  }

  scheduleSave () {
    clearTimeout(this.timer)
    this.timer = setTimeout(() => this.save(), SAVE_DELAY)
  }

  save () {
    clearTimeout(this.timer)
    if (this.serialize() !== this.lastSaved) this.write()
  }

  submit () {
    clearTimeout(this.timer)
    this.write()
    try {
      sessionStorage.setItem(SUBMITTED_KEY, this.key)
    } catch (error) {
      console.warn('Could not track the submitted post.', error)
    }
  }

  write () {
    const fields = this.readFields()
    try {
      localStorage.setItem(this.key, JSON.stringify({ savedAt: Date.now(), fields }))
      this.lastSaved = JSON.stringify(fields)
      return true
    } catch (error) {
      // Storage is full or blocked. The editor itself must keep working.
      console.warn('Could not autosave the post.', error)
      return false
    }
  }

  restore () {
    const { key, draft } = this.offered
    // Keep anything written since the page opened as a copy of its own.
    this.save()
    this.writeFields(draft.fields)
    this.key = this.newKey()
    if (this.write()) this.remove(key)
    this.bannerTarget.classList.add('hidden')
    this.dispatch('restored')
  }

  discard () {
    this.remove(this.offered.key)
    this.offerNext()
  }

  offerNext () {
    this.offered = this.findDrafts()[0]
    this.bannerTarget.classList.toggle('hidden', !this.offered)
    if (!this.offered) return

    const { savedAt, fields } = this.offered.draft
    this.timeTarget.textContent = new Date(savedAt).toLocaleString()
    this.excerptTarget.textContent = this.excerpt(fields)
  }

  // Copies for this page, newest first. Those that match what the server already has are deleted.
  findDrafts () {
    const drafts = []
    for (const key of this.storedKeys()) {
      if (key === this.key) continue
      const draft = this.read(key)
      if (!draft) continue
      if (!this.boundValue && JSON.stringify(draft.fields) === this.serialize()) {
        this.remove(key)
      } else {
        drafts.push({ key, draft })
      }
    }
    return drafts.sort((a, b) => b.draft.savedAt - a.draft.savedAt)
  }

  storedKeys () {
    try {
      return Object.keys(localStorage).filter(key => key.startsWith(this.keyPrefix))
    } catch (error) {
      return []
    }
  }

  read (key) {
    try {
      return JSON.parse(localStorage.getItem(key))
    } catch (error) {
      return null
    }
  }

  remove (key) {
    try {
      localStorage.removeItem(key)
    } catch (error) {
      console.warn('Could not delete the autosaved post.', error)
    }
  }

  takeSubmittedKey () {
    try {
      const key = sessionStorage.getItem(SUBMITTED_KEY)
      sessionStorage.removeItem(SUBMITTED_KEY)
      return key
    } catch (error) {
      return null
    }
  }

  get keyPrefix () {
    return `${PREFIX}:${this.scopeValue}:`
  }

  newKey () {
    return `${this.keyPrefix}${Date.now().toString(36)}${Math.random().toString(36).slice(2)}`
  }

  excerpt (fields) {
    const content = new DOMParser().parseFromString((fields.e_content || []).join(' '), 'text/html').body.textContent
    const text = [...(fields.p_name || []), content].filter(value => value).join(' – ')
    return text.length > EXCERPT_LENGTH ? `${text.slice(0, EXCERPT_LENGTH)}…` : text
  }

  serialize () {
    return JSON.stringify(this.readFields())
  }

  // Every field the author can change, as {name: [values]}.
  readFields () {
    const fields = {}
    for (const element of this.fieldElements()) {
      fields[element.name] = fields[element.name] || []
      if (this.isCheckable(element)) {
        if (element.checked) fields[element.name].push(element.value)
      } else {
        fields[element.name].push(element.value)
      }
    }
    return fields
  }

  writeFields (fields) {
    this.addMissingForms(fields)
    for (const element of this.fieldElements()) {
      const values = fields[element.name]
      if (!values || element.name.endsWith('-TOTAL_FORMS')) continue
      if (this.isCheckable(element)) {
        element.checked = values.includes(element.value)
        continue
      }
      element.value = values[0]
      const trix = element.id && this.form.querySelector(`trix-editor[input="${element.id}"]`)
      if (trix) trix.editor.loadHTML(values[0])
    }
  }

  // Add rows to formsets until there are as many as in the copy.
  addMissingForms (fields) {
    for (const total of this.form.querySelectorAll('[name$="-TOTAL_FORMS"]')) {
      const button = this.form.querySelector(`[data-total-form-id="${total.id}"]`)
      const missing = Number((fields[total.name] || [0])[0]) - Number(total.value)
      for (let i = 0; button && i < missing; i++) button.click()
    }
  }

  fieldElements () {
    return Array.from(this.form.elements).filter(element =>
      element.name &&
      !['button', 'submit', 'file'].includes(element.type) &&
      !element.closest('trix-toolbar') &&
      // These belong to the page rather than the author: the CSRF token and the formset's record of existing rows.
      element.name !== 'csrfmiddlewaretoken' &&
      !/-(INITIAL_FORMS|id)$/.test(element.name)
    )
  }

  isCheckable (element) {
    return element.type === 'checkbox' || element.type === 'radio'
  }
}
