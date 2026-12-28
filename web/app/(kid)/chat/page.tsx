import type { Metadata } from "next";
import { site } from "@/copy/site";
import { ChatScreen } from "@/components/chat/ChatScreen";

export const metadata: Metadata = { title: site.pages.chat };

export default function Page() {
  return <ChatScreen />;
}
