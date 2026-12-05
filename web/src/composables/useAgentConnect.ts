import { onUnmounted, ref } from "vue";
import { ElMessage } from "element-plus";
import { http } from "@/api/http";

export function triggerProtocolUri(uri: string): boolean {
  if (!/^monkeyhub:\/\//i.test(uri.trim())) {
    return false;
  }
  const link = document.createElement("a");
  link.href = uri;
  link.style.display = "none";
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  return true;
}

/**
 * One-click local Agent handoff: wakes the `monkeyhub://` protocol, then polls
 * `/agents` for a newly ONLINE host. The caller refreshes its own data on success.
 */
export function useAgentConnect(onConnected: () => void | Promise<void>) {
  const connecting = ref(false);
  let timer: number | undefined;
  let disposed = false;
  let runSeq = 0;

  function stop() {
    runSeq += 1;
    if (timer !== undefined) {
      window.clearInterval(timer);
      timer = undefined;
    }
    connecting.value = false;
  }

  async function connect() {
    stop();
    const mySeq = runSeq;
    connecting.value = true;
    try {
      const [{ data: info }, { data: agents }] = await Promise.all([
        http.get("/agents/connect-info"),
        http.get("/agents"),
      ]);
      if (disposed || mySeq !== runSeq) return;

      const prevOnline = new Set(
        (agents || [])
          .filter((a: any) => a.status === "ONLINE")
          .map((a: any) => a.id)
      );

      if (!info?.protocol_uri || !triggerProtocolUri(String(info.protocol_uri))) {
        ElMessage.error("服务端未返回合法的 monkeyhub:// 协议连接地址");
        connecting.value = false;
        return;
      }

      ElMessage.info({
        message:
          "正在唤起本机 MonkeyHub Agent，请在浏览器弹窗中允许打开。若首次使用无响应，请在「设备与节点池 → 接入远程宿主机 Agent」完成一次性协议注册。",
        duration: 6000,
      });

      let attempts = 0;
      let pollInFlight = false;
      timer = window.setInterval(async () => {
        if (disposed || mySeq !== runSeq || pollInFlight) return;
        pollInFlight = true;
        attempts += 1;
        try {
          const { data: latest } = await http.get("/agents");
          if (disposed || mySeq !== runSeq) return;
          const hasNewOnline = (latest || []).some(
            (a: any) => a.status === "ONLINE" && !prevOnline.has(a.id)
          );
          if (hasNewOnline) {
            ElMessage.success("本机宿主机节点已上线！");
            stop();
            await onConnected();
            return;
          }
        } catch {
          // transient poll failure
        } finally {
          pollInFlight = false;
        }
        if (!disposed && attempts >= 6 && mySeq === runSeq) {
          stop();
          ElMessage.warning({
            message:
              "未检测到新的本机 Agent 上线（若本机节点已在线可忽略）。请确认宿主机已安装 Python 环境并完成协议注册，或在「设备与节点池 → 接入远程宿主机 Agent」查看手动命令行启动方式。",
            duration: 6000,
          });
        }
      }, 2500);
    } catch (err: any) {
      if (disposed || mySeq !== runSeq) return;
      ElMessage.error(err?.response?.data?.detail || "获取本机连接信息失败");
      connecting.value = false;
    }
  }

  onUnmounted(() => {
    disposed = true;
    stop();
  });

  return { connecting, connect, stop };
}
