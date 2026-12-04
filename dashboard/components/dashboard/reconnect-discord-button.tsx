"use client";

import { signIn } from "next-auth/react";
import { Button } from "@/components/ui/button";

export function ReconnectDiscordButton() {
  return (
    <Button
      onClick={() => signIn("discord", { callbackUrl: "/dashboard/guilds" })}
      className="bg-red-600 hover:bg-red-500 text-white"
    >
      Reconnect Discord
    </Button>
  );
}
