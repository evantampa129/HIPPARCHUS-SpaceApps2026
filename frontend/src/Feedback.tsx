// HIPPARCHUS: "Give feedback" links. Nothing is sent or stored by this app; each link opens the owner's Google Form in a new tab. All hidden while the form address is empty.
import config from "./feedbackConfig.json";
import { feedbackEnabled, feedbackUrl } from "./feedback";

export const feedbackOn = feedbackEnabled(config);

// Link to the feedback form; it renders nothing while the form address is empty.
export function FeedbackLink({ star, answer, testid = "feedback-link", children = "Give feedback (2 min)" }: { star?: string; answer?: string; testid?: string; children?: string }) {
  const href = feedbackUrl(config, star, answer);
  if (!href) return null;
  return <a className="linkish" href={href} target="_blank" rel="noopener noreferrer" data-testid={testid}>{children}</a>;
}

/** Under a result: was the answer clear? Yes and No open the form with the star and the sentence filled in. */
export function ResultFeedback({ star, answer }: { star: string; answer: string }) {
  const yes = feedbackUrl(config, star, answer, "Yes");
  const no = feedbackUrl(config, star, answer, "No");
  if (!yes || !no) return null;
  return (
    <div className="result-feedback" data-testid="result-feedback">
      <p className="rf-q">Was this answer clear? <a href={yes} target="_blank" rel="noopener noreferrer" data-testid="feedback-yes">Yes</a> / <a href={no} target="_blank" rel="noopener noreferrer" data-testid="feedback-no">No</a></p>
      <p className="hint rf-note">Opens a Google Form. Optional; no data is stored by this app.</p>
    </div>
  );
}
