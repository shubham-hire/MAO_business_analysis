import { Icon } from "../Icon";

export function EmptyState({ onStartNewRun }: { onStartNewRun?: () => void }) {
  return (
    <div className="empty-state">
      <div>
        <div className="section-marker section-marker-dark">No snapshots yet</div>
        <h3>Start with a product question.</h3>
        <p>Define the product, confirm its market, then review evidence you can open and verify.</p>
        <button className="button button-dark" type="button" onClick={onStartNewRun}>Start your first run <Icon name="arrowUpRight" /></button>
      </div>
      <ol className="empty-steps">
        <li><span>01</span> Define the product</li>
        <li><span>02</span> Confirm the market</li>
        <li><span>03</span> Review the evidence</li>
      </ol>
    </div>
  );
}
