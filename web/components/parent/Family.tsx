"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { get, post } from "@/lib/api";
import { setAuth } from "@/lib/auth";
import { auth, child as childSchema, type Child } from "@/lib/schemas";
import { useRole } from "@/lib/use-auth";
import { Bo } from "../bo/Bo";
import { Button, ButtonLink, Notice, Sheet } from "../ui/ui";
import { Card, day, Field, Page, Problem } from "./ui";

const list = z.object({ students: z.array(childSchema) });

export function Family() {
  const me = useRole("parent");
  const [adding, setAdding] = useState(false);
  const { data, error } = useQuery({ queryKey: ["students"], queryFn: () => get(list, "/students"), enabled: !!me });
  if (!me) return null;
  const kids = data?.students;
  return (
    <Page title={`Chào ${me.profile.nickname}`} signOut>
      <Problem error={error} />
      {kids?.length === 0 && (
        <Card className="flex items-center gap-4">
          <Bo mood="talking" still className="h-28 shrink-0" />
          <p>Thêm hồ sơ cho con để bắt đầu. Sau đó bố mẹ và con cùng xem phần đồng ý sử dụng.</p>
        </Card>
      )}
      {kids?.map((k) => <ChildCard key={k.student_id} child={k} />)}
      {kids && <Button tone={kids.length ? "paper" : "bo"} icon="plus" onPress={() => setAdding(true)}>Thêm hồ sơ con</Button>}
      <Sheet title="Thêm hồ sơ con" open={adding} onClose={() => setAdding(false)}>
        <AddChild onDone={() => setAdding(false)} />
      </Sheet>
    </Page>
  );
}

function ChildCard({ child }: { child: Child }) {
  const router = useRouter();
  const [asking, setAsking] = useState(false);
  const [pin, setPin] = useState("");
  const [entering, setEntering] = useState(false);
  const [failure, setFailure] = useState<unknown>(null);
  const ready = child.consents_active.includes("app_use");
  const q = `?student=${child.student_id}`;

  async function enter(withPin?: string) {
    setFailure(null);
    setEntering(true);
    try {
      setAuth(await post(auth, "/auth/login", { grant_type: "child_profile", student_id: child.student_id, pin: withPin }));
      router.push("/pick/");
    } catch (error) {
      setEntering(false);
      setFailure(error);
    }
  }
  return (
    <Card className="flex flex-col gap-4">
      <div>
        <h2 className="text-2xl">{child.nickname}</h2>
        {child.classes.length > 0 && <p className="text-ink-soft">Lớp {child.classes.map((c) => c.name).join(", ")}</p>}
      </div>
      {child.deletion_due_at ? (
        <Notice>Đã nhận yêu cầu xóa. Toàn bộ dữ liệu của con sẽ được xóa trước ngày {day(child.deletion_due_at)}.</Notice>
      ) : ready ? (
        <Button isDisabled={entering} onPress={() => (child.has_pin ? setAsking(true) : void enter())}>Đưa máy cho {child.nickname}</Button>
      ) : (
        <>
          <p>Để con vào học, bố mẹ và con cần đồng ý.</p>
          <ButtonLink href={`/consent/${q}`}>Xem và đồng ý</ButtonLink>
        </>
      )}
      <div className="grid gap-3 sm:grid-cols-2">
        <ButtonLink tone="paper" href={`/report/${q}`}>Báo cáo</ButtonLink>
        <ButtonLink tone="paper" href={`/data/${q}`}>Dữ liệu và đồng ý</ButtonLink>
      </div>
      {!asking && <Problem error={failure} />}
      <Sheet title={`Mã PIN của ${child.nickname}`} open={asking} onClose={() => setAsking(false)}>
        <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); void enter(pin); }}>
          <Field id="pin" label="4 chữ số" inputMode="numeric" autoComplete="off" maxLength={4} value={pin} onChange={(e) => setPin(e.target.value.replace(/\D/g, ""))} />
          <Problem error={failure} />
          <Button type="submit" isDisabled={pin.length !== 4 || entering}>Vào học</Button>
        </form>
      </Sheet>
    </Card>
  );
}

const YEAR = new Date().getFullYear();
const schema = z.object({
  nickname: z.string().trim().min(1, "Nhập biệt danh của con.").max(20, "Tối đa 20 ký tự."),
  birth_year: z.coerce.number<string>().min(YEAR - 16, "Kiểm tra lại năm sinh.").max(YEAR - 5, "Kiểm tra lại năm sinh."),
  relationship: z.enum(["mother", "father", "guardian", "other"]),
  real_name: z.string().trim().max(80),
  pin: z.string().regex(/^(\d{4})?$/, "Mã PIN gồm đúng 4 chữ số."),
});

function AddChild({ onDone }: { onDone: () => void }) {
  const client = useQueryClient();
  const router = useRouter();
  const [failure, setFailure] = useState<unknown>(null);
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm({
    resolver: zodResolver(schema),
    defaultValues: { nickname: "", birth_year: "", relationship: "mother" as const, real_name: "", pin: "" },
  });
  return (
    <form
      noValidate
      className="flex flex-col gap-4"
      onSubmit={handleSubmit(async (v) => {
        setFailure(null);
        try {
          const made = await post(childSchema, "/students", { ...v, real_name: v.real_name || undefined, pin: v.pin || undefined });
          await client.invalidateQueries({ queryKey: ["students"] });
          onDone();
          router.push(`/consent/?student=${made.student_id}`);
        } catch (error) {
          setFailure(error);
        }
      })}
    >
      <Field id="kid-nickname" label="Biệt danh của con" hint="Bơ gọi con bằng tên này. Chọn tên vui, không phải tên thật." error={errors.nickname?.message} {...register("nickname")} />
      <Field id="kid-year" label="Năm sinh" inputMode="numeric" maxLength={4} error={errors.birth_year?.message} {...register("birth_year")} />
      <Field id="kid-rel" label="Bạn là" {...register("relationship")}>
        <option value="mother">Mẹ</option>
        <option value="father">Bố</option>
        <option value="guardian">Người giám hộ</option>
        <option value="other">Người thân khác</option>
      </Field>
      <Field id="kid-real" label="Tên thật của con (không bắt buộc)" hint="Được mã hóa, chỉ dùng để che đi nếu con lỡ gõ tên mình. Không gửi cho dịch vụ AI." autoComplete="off" {...register("real_name")} />
      <Field id="kid-pin" label="Mã PIN 4 số (không bắt buộc)" hint="Nên đặt nếu nhiều bé dùng chung máy." inputMode="numeric" maxLength={4} autoComplete="off" error={errors.pin?.message} {...register("pin")} />
      <Problem error={failure} />
      <Button type="submit" isDisabled={isSubmitting}>Lưu hồ sơ</Button>
    </form>
  );
}
