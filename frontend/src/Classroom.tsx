import { useCallback, useEffect, useRef, useState } from "react";
import { API } from "./api";
import { CODE_LENGTH, ORDER, QUESTIONS, cleanCode, tally, type ClassState, type QuestionId } from "./classroom";

// Written mostly by an AI coding assistant (Anthropic Claude).
// Classroom mode: a teacher starts a class and reads the counts; a pupil types the code and answers three fixed questions.
// The server keeps only counts (backend/hipparchus/api_class.py). The browser remembers how far it got, so a reload does not vote twice.

const picture = (name: string) => `${import.meta.env.BASE_URL}fooled/${name}.png`;
const storageKey = (code: string) => `hipparchus.class.${code}`;

async function call(path: string, method: "GET" | "POST" = "GET"): Promise<ClassState> {
  const r = await fetch(`${API}${path}`, { method });
  const body = await r.json().catch(() => null);
  if (!r.ok || !body?.questions) throw new Error(body?.detail ?? "Classroom mode is not available on this server.");
  return body;
}

const remembered = (code: string): number => {
  try { return Number(window.localStorage.getItem(storageKey(code))) || 0; } catch { return 0; }
};
const remember = (code: string, step: number) => {
  try { window.localStorage.setItem(storageKey(code), String(step)); } catch { /* storage blocked: the count is then not protected from a reload */ }
};

export default function Classroom({ on, onBack }: { on: boolean; onBack: () => void }) {
  const [role, setRole] = useState<"choose" | "teacher" | "pupil">("choose");
  const [typed, setTyped] = useState("");
  const [state, setState] = useState<ClassState | null>(null);
  const [step, setStep] = useState(0);            // the pupil's next question; ORDER.length when done
  const [revealed, setRevealed] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const head = useRef<HTMLHeadingElement>(null);
  const moved = useRef(false);

  useEffect(() => { if (moved.current) head.current?.focus(); }, [role, step, revealed]);

  const run = useCallback(async (work: () => Promise<void>) => {
    setBusy(true); setError(null);
    try { await work(); } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }, []);

  const start = () => run(async () => { const s = await call("/class", "POST"); moved.current = true; setState(s); setRole("teacher"); });
  const join = (e: React.FormEvent) => {
    e.preventDefault();
    void run(async () => {
      if (typed.length !== CODE_LENGTH) throw new Error(`The class code has ${CODE_LENGTH} letters and digits.`);
      const s = await call(`/class/${typed}`);
      moved.current = true; setState(s); setStep(remembered(typed)); setRevealed(false); setRole("pupil");
    });
  };
  const vote = (q: QuestionId, choice: number) => run(async () => {
    const s = await call(`/class/${state!.code}/answer?q=${q}&choice=${choice}`, "POST");
    moved.current = true; setState(s);
    remember(s.code, step + 1);
    if (q === "case") setRevealed(true);
    setStep(step + 1);
  });

  // The teacher's table refreshes itself.
  const code = role === "teacher" ? state?.code : undefined;
  useEffect(() => {
    if (!code) return;
    const t = window.setInterval(() => { call(`/class/${code}`).then(setState).catch((e) => setError((e as Error).message)); }, 4000);
    return () => window.clearInterval(t);
  }, [code]);

  const question = role === "pupil" && !revealed && step < ORDER.length ? ORDER[step] : null;
  return (
    <section className="card classroom" data-testid="classroom" aria-labelledby="class-h">
      <p><button type="button" className="btn" data-testid="class-back" onClick={onBack}>← Back</button></p>
      <h2 id="class-h">Classroom mode</h2>
      {error && <p className="warn" role="alert" data-testid="class-error">{error}</p>}

      {!on && <p data-testid="class-off">Classroom mode is not turned on on this server.</p>}

      {on && role === "choose" && <>
        <p>A class answers one question, votes on a real case, sees why, and answers the question again. No names, no accounts and no typed answers. The server keeps only counts, for at most 24 hours.</p>
        <p><button type="button" className="btn primary" data-testid="class-start" disabled={busy} onClick={() => void start()}>I am the teacher: start a class</button></p>
        <form onSubmit={join}>
          <label>Class code from your teacher
            <input data-testid="class-code-input" value={typed} autoComplete="off" autoCapitalize="characters" spellCheck={false} onChange={(e) => setTyped(cleanCode(e.target.value))} />
          </label>
          <button type="submit" className="btn" data-testid="class-join" disabled={busy}>Join</button>
        </form>
        <p><a href={`${import.meta.env.BASE_URL}class/classroom_el_DRAFT.pdf`} target="_blank" rel="noopener noreferrer" data-testid="class-pdf-el">Οδηγίες για εκπαιδευτικούς στα ελληνικά (DRAFT, PDF)</a></p>
      </>}

      {role === "teacher" && state && <>
        <h3 ref={head} tabIndex={-1}>Class code</h3>
        <p className="class-code" data-testid="class-code">{state.code}</p>
        <p className="hint">Pupils open this page, type the code and press Join. The class is deleted after 24 hours, or if the server restarts. Percentages appear from {state.min_for_percent} answers.</p>
        {ORDER.map((q) => (
          <table key={q} className="class-table" data-testid={`class-table-${q}`}>
            <caption>{QUESTIONS[q].title}: {QUESTIONS[q].text} ({state.questions[q].n} {state.questions[q].n === 1 ? "answer" : "answers"})</caption>
            <tbody>{QUESTIONS[q].choices.map((c, i) => <tr key={c}><th scope="row">{c}</th><td>{tally(state.questions[q], i)}</td></tr>)}</tbody>
          </table>
        ))}
        <p className="hint">A difference between the first and last question in one class does not show that the activity works.</p>
      </>}

      {role === "pupil" && state && <>
        {(question === "case" || revealed) && (
          <div className="fooled-pictures">
            <figure><img src={picture("refused_a")} width={320} height={320} alt="RW Aurigae, first picture: the star inside the blue ring" /><figcaption>First picture</figcaption></figure>
            <figure><img src={picture("refused_b")} width={320} height={320} alt="RW Aurigae, second picture: the star inside the blue ring" /><figcaption>Second picture</figcaption></figure>
          </div>
        )}
        {question && <>
          <h3 ref={head} tabIndex={-1}>{QUESTIONS[question].title}</h3>
          <p id="class-q">{QUESTIONS[question].text}</p>
          <div className="class-choices" role="group" aria-labelledby="class-q">
            {QUESTIONS[question].choices.map((c, i) => <button key={c} type="button" className="btn" data-testid={`class-choice-${i}`} disabled={busy} onClick={() => void vote(question, i)}>{c}</button>)}
          </div>
        </>}
        {revealed && <>
          <h3 ref={head} tabIndex={-1}>These two pictures cannot tell</h3>
          <p data-testid="class-reason">They see the star at different wavelengths, more than half a filter channel apart. A star's brightness depends on wavelength, so the difference may be the star's colour and not a change in time. It does not show that the star stayed the same either.</p>
          <p><button type="button" className="btn primary" data-testid="class-next" onClick={() => { moved.current = true; setRevealed(false); }}>Next question</button></p>
        </>}
        {!question && !revealed && <>
          <h3 ref={head} tabIndex={-1}>Done</h3>
          <p data-testid="class-done">Your answers are counted. Look at your teacher's screen.</p>
        </>}
      </>}
    </section>
  );
}
