import test from 'node:test'
import assert from 'node:assert/strict'
import { isDirectFormRequest } from '../src/forms/intent.js'

test('direct requests to fill or prepare a form open the reviewed form workflow', () => {
  for (const message of [
    'ja kannst du mir den antrag ausfüllen?',
    'Kannst du mir bitte den Pflegegeldantrag ausfüllen?',
    'Könnten Sie das Formular für mich vorbereiten?',
    'Bitte füll mir den Antrag aus.',
    'Fülle bitte den Antrag für mich aus!',
    'Füllen Sie bitte meinen Antrag aus.',
    'Bitte bereite das Formular vor.',
    'Bitte den Antrag ausfüllen.',
    'Hilf mir bitte beim Ausfüllen des Antrags.',
    'Würdest du mir helfen, das Formular auszufüllen?',
    'Kannst du mit mir das Formular vorbereiten?',
    'Ich möchte, dass du den Antrag ausfüllst.',
  ]) assert.equal(isDirectFormRequest(message), true, message)
})

test('information questions and self-directed form plans stay in the normal chat', () => {
  for (const message of [
    'Wie fülle ich den Antrag aus?',
    'Wie kann ich den Antrag ausfüllen?',
    'Kann ich den Antrag selbst ausfüllen?',
    'Kannst du mir erklären, wie ich den Antrag ausfülle?',
    'Kannst du mir sagen, wo ich das Formular ausfüllen kann?',
    'Wie kannst du mir beim Ausfüllen des Antrags helfen?',
    'Ich möchte den Antrag ausfüllen.',
    'Welche Unterlagen brauche ich zum Ausfüllen des Antrags?',
    'Wo bekomme ich den Antrag?',
    'Was ist Pflegegeld?',
    'Bitte erkläre mir das Formular.',
    'Kannst du mir den Antrag zeigen?',
  ]) assert.equal(isDirectFormRequest(message), false, message)
})

test('negation and cancellation never start preparation', () => {
  for (const message of [
    'Bitte fülle den Antrag nicht aus.',
    'Kannst du mir keinen Antrag ausfüllen?',
    'Bitte kein Formular vorbereiten.',
    'Nein, bitte den Antrag doch nicht ausfüllen.',
    'Formular vorbereiten abbrechen',
    'Stopp, bitte füll den Antrag aus.',
    'Bitte Formularvorbereitung stornieren.',
  ]) assert.equal(isDirectFormRequest(message), false, message)
  assert.equal(isDirectFormRequest(''), false)
  assert.equal(isDirectFormRequest(null), false)
})
