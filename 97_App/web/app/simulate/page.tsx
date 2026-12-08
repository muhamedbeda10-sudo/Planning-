import { Moved } from "@/components/Moved";

// What-if is a step of New plan now (Beda 03-12: one workflow, no duplicate screens).
export default function Simulate() {
  return <Moved to="/new/#what-if" what="What-if" where="New plan (step 5)" />;
}
