"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

export default function RootRedirectPage() {
  const router = useRouter();

  useEffect(() => {
    router.replace("/parent");
  }, [router]);

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#FAF8F5] text-sm font-medium text-[#4B5563]">
      Opening KutumbOS Parent Home...
    </div>
  );
}
