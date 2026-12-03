import Head from "next/head";
import Dashboard from "../components/dashboard";

export default function Home() {
  return (
    <>
      <Head>
        <title>LAN Guard</title>
        <meta name="description" content="Private Ethernet status and alarm controls" />
        <meta name="viewport" content="width=device-width, initial-scale=1" />
      </Head>
      <Dashboard />
    </>
  );
}
