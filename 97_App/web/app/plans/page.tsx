import { Moved } from "@/components/Moved";

// Plans is the home page now (Beda 03-12); a plan itself stays at /plans/view/.
export default function PlansMoved() {
  return <Moved to="/" what="Plans" where="the home page" />;
}
