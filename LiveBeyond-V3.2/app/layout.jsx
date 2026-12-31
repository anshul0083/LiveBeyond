import "./style.css";
export const metadata = {
  title: "LiveBeyond V3.2 · AI trip planner",
  description:
    "Discover a destination and build your trip with a personal AI travel guide.",
};
export default function Layout({ children }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
