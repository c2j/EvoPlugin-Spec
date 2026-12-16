import { useEffect, useState } from 'react';

interface Bridge {
  invoke<T = unknown>(cmd: string, args?: unknown): Promise<T>;
  subscribe(topic: string, cb: (payload: any) => void): () => void;
  onContextOpen(cb: (params: any) => void): () => void;
  openWorkbench(id: string, params?: Record<string, string>): Promise<boolean>;
  draftChatPrompt(prompt: string): void;
}

declare global {
  interface Window {
    __EVOBUDDY_BRIDGE__?: Bridge;
  }
}

export default function App() {
  const [logs, setLogs] = useState<string[]>([]);
  const [jobId, setJobId] = useState<string>('');

  const note = (line: string) => setLogs((prev) => [...prev, line]);

  useEffect(() => {
    const bridge = window.__EVOBUDDY_BRIDGE__;
    if (!bridge) {
      note('bridge 未注入：本页面必须通过 EvoBuddy 工作台打开');
      return;
    }
    const offProgress = bridge.subscribe('job.progress', (ev) => {
      setLogs((prev) => [...prev, `[${ev.jobId}] ${ev.name}: ${ev.pct}%`]);
    });
    const offContext = bridge.onContextOpen((params) => {
      setLogs((prev) => [...prev, `[context] ${JSON.stringify(params)}`]);
    });
    // 宿主自己发的生命周期事件：协议降级与动作拒绝都该看得见，而不是静默丢弃。
    const offDegraded = bridge.subscribe('plugin.degraded', (ev) => {
      setLogs((prev) => [...prev, `[host] 协议降级: ${ev?.reason ?? ''}`]);
    });
    const offRejected = bridge.subscribe('plugin.action_rejected', (ev) => {
      setLogs((prev) => [...prev, `[host] 动作被拒 ${ev?.type ?? ''}: ${ev?.reason ?? ''}`]);
    });
    return () => {
      offProgress();
      offContext();
      offDegraded();
      offRejected();
    };
  }, []);

  const handleStart = async () => {
    const bridge = window.__EVOBUDDY_BRIDGE__;
    if (!bridge) {
      note('bridge 未注入，rpc.invoke 无处可发');
      return;
    }
    try {
      const res = await bridge.invoke<{ jobId: string }>('job.start', { name: 'Kylin-Smoke' });
      setJobId(res.jobId);
      note(`[rpc] job.start → ${res.jobId}`);
    } catch (err: any) {
      note(`[rpc] job.start 失败: ${err?.message ?? String(err)}`);
    }
  };

  // 宿主 → 插件：4 MiB 参数（页面请求体上限 8 MiB），超过内联阈值后走 file-ref。
  const handleBigArgs = async () => {
    const bridge = window.__EVOBUDDY_BRIDGE__;
    if (!bridge) {
      note('bridge 未注入，rpc.invoke 无处可发');
      return;
    }
    try {
      const res = await bridge.invoke<{ bytes: number; spilled: boolean }>('blob.echo', {
        blob: 'a'.repeat(4 * 1024 * 1024),
      });
      note(`[rpc] blob.echo → ${res.bytes} 字节，${res.spilled ? '经 file-ref 送达' : '内联送达'}`);
    } catch (err: any) {
      note(`[rpc] blob.echo 失败: ${err?.message ?? String(err)}`);
    }
  };

  // 插件 → 宿主：12 MiB 结果，超过 8 MiB 帧上限，只能经 file-ref 回传。
  const handleBigResult = async () => {
    const bridge = window.__EVOBUDDY_BRIDGE__;
    if (!bridge) {
      note('bridge 未注入，rpc.invoke 无处可发');
      return;
    }
    try {
      const res = await bridge.invoke<{ blob: string }>('blob.generate', {
        bytes: 12 * 1024 * 1024,
      });
      note(`[rpc] blob.generate → ${res.blob.length} 字节（> 8 MiB 帧上限）`);
    } catch (err: any) {
      note(`[rpc] blob.generate 失败: ${err?.message ?? String(err)}`);
    }
  };

  // 插件 → 宿主：host.action 已声明类型之一，跳转由 shell 解析。
  const handleBackendJump = async () => {
    const bridge = window.__EVOBUDDY_BRIDGE__;
    if (!bridge) {
      note('bridge 未注入，rpc.invoke 无处可发');
      return;
    }
    try {
      await bridge.invoke('action.jump', {});
      note('[rpc] action.jump → 已发出 open_eb_action');
    } catch (err: any) {
      note(`[rpc] action.jump 失败: ${err?.message ?? String(err)}`);
    }
  };

  // 未声明的 host.action 类型：宿主应回一条 plugin.action_rejected 事件。
  const handleUnknownAction = async () => {
    const bridge = window.__EVOBUDDY_BRIDGE__;
    if (!bridge) {
      note('bridge 未注入，rpc.invoke 无处可发');
      return;
    }
    try {
      await bridge.invoke('action.unknown', {});
      note('[rpc] action.unknown → 等一条 plugin.action_rejected');
    } catch (err: any) {
      note(`[rpc] action.unknown 失败: ${err?.message ?? String(err)}`);
    }
  };

  return (
    <div className="p-6 font-sans text-slate-900 bg-slate-50 min-h-screen space-y-4">
      <div className="flex items-center justify-between bg-white border border-slate-200 rounded-lg p-4">
        <div>
          <h1 className="text-lg font-semibold">外部独立插件参考工作台</h1>
          <p className="text-xs text-slate-500">EvoBuddy Out-of-Process Workbench (Tailwind v3 / chrome 86)</p>
        </div>
        <div className="flex flex-wrap gap-2 justify-end">
          <button onClick={handleStart} className="px-3 py-1.5 bg-blue-600 text-white text-sm rounded">
            触发后台推流任务
          </button>
          <button
            onClick={() => window.__EVOBUDDY_BRIDGE__?.draftChatPrompt(`请帮分析任务 ${jobId} 的日志`)}
            className="px-3 py-1.5 border border-slate-300 text-sm rounded bg-white"
          >
            预填到对话助手
          </button>
          <button onClick={handleBigArgs} className="px-3 py-1.5 border border-slate-300 text-sm rounded bg-white">
            上传 4 MiB 参数
          </button>
          <button onClick={handleBigResult} className="px-3 py-1.5 border border-slate-300 text-sm rounded bg-white">
            回传 12 MiB 结果
          </button>
          <button onClick={handleBackendJump} className="px-3 py-1.5 border border-slate-300 text-sm rounded bg-white">
            后端发起跳转
          </button>
          <button onClick={handleUnknownAction} className="px-3 py-1.5 border border-slate-300 text-sm rounded bg-white">
            发一个未知动作
          </button>
        </div>
      </div>
      <pre className="bg-slate-900 text-slate-100 p-4 rounded-lg text-xs font-mono min-h-[160px]">
        {logs.length ? logs.join('\n') : '等待点击触发后台推流...'}
      </pre>
    </div>
  );
}
