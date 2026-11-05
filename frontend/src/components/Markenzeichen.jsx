import svLogo from '../assets/sv-logo.png'
import svZeichen from '../assets/sv-zeichen.png'

// Logo der österreichischen Sozialversicherung (Nutzung für den Prototyp freigegeben), Quelle: sozialversicherung.at.
// Markenzeichen = nur der Tropfen mit „SV“ (Seitenleiste, leerer Chat); SvLogo = Tropfen mit Schriftzug (Anmeldung).
export default function Markenzeichen({ gross = false }) {
  return <img className={`markenzeichen${gross ? ' markenzeichen--gross' : ''}`} src={svZeichen} alt="" />
}

export function SvLogo() {
  return <img className="sv-logo" src={svLogo} alt="Österreichische Sozialversicherung" />
}
