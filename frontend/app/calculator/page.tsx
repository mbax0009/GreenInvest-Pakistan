import { Calculator } from "@/components/Calculator";

export default function CalculatorPage() {
  return <>
    <noscript>
      <section className="calculator-nojs">
        <span>GreenInvest calculator</span>
        <h1>Your solar decision workspace is available.</h1>
        <p>JavaScript is required to run the personalised calculation, compare configurations and create downloads. Enable it to open the complete decision workspace.</p>
        <div><a href="/">Return home</a></div>
      </section>
    </noscript>
    <Calculator />
  </>;
}
