interface Window {
  sg: {
    flush: (project: any) => boolean;
    call: (op: string, d?: any) => Promise<any>;
    listen: (f: (data: any) => void) => void;
    drop: (file: File) => Promise<string>;
  };
}
