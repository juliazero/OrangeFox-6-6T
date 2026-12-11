/* Standalone LZMA-alone encoder for the OP6xT installer.
 * Uses the AOSP public-domain 7-Zip SDK, single-threaded fast mode.
 * No Android dynamic libraries or root-manager BusyBox applets needed.
 */
#include <stddef.h>
#include "LzmaEnc.h"
#ifdef OP6XT_HOST
#include <stdlib.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <string.h>
static void *allocmem(size_t n){return malloc(n);}
static void freemem(void *p){free(p);}
static long readfd(int fd,void *b,size_t n){long r;do{r=read(fd,b,n);}while(r<0&&errno==EINTR);return r;}
static long writefd(int fd,const void *b,size_t n){long r;do{r=write(fd,b,n);}while(r<0&&errno==EINTR);return r;}
#else
static long sc(long nr,long a,long b,long c,long d,long e,long f){
    register long x0 __asm__("x0")=a,x1 __asm__("x1")=b,x2 __asm__("x2")=c,
        x3 __asm__("x3")=d,x4 __asm__("x4")=e,x5 __asm__("x5")=f,x8 __asm__("x8")=nr;
    __asm__ volatile("svc 0":"+r"(x0):"r"(x1),"r"(x2),"r"(x3),"r"(x4),"r"(x5),"r"(x8):"memory","cc");
    return x0;
}
static void *allocmem(size_t n){
    if(n>268435456UL)return NULL;
    size_t bytes=n+16;
    long r=sc(222,0,bytes,3,0x22,-1,0);
    if((unsigned long)r>=(unsigned long)-4095)return NULL;
    *(size_t *)r=bytes;
    return (void *)(r+16);
}
static void freemem(void *p){if(p){char *base=(char *)p-16;sc(215,(long)base,*(size_t *)base,0,0,0,0);}}
void *memcpy(void *restrict dst,const void *restrict src,size_t n){
    unsigned char *d=dst;const unsigned char *s=src;
    for(size_t i=0;i<n;i++)d[i]=s[i];
    return dst;
}
void *memset(void *dst,int v,size_t n){
    unsigned char *d=dst;for(size_t i=0;i<n;i++)d[i]=(unsigned char)v;return dst;
}
void *memmove(void *dst,const void *src,size_t n){
    unsigned char *d=dst;const unsigned char *s=src;
    if((unsigned long)d<(unsigned long)s)for(size_t i=0;i<n;i++)d[i]=s[i];
    else while(n){--n;d[n]=s[n];}
    return dst;
}
static long readfd(int fd,void *b,size_t n){long r;do{r=sc(63,fd,(long)b,n,0,0,0);}while(r==-4);return r;}
static long writefd(int fd,const void *b,size_t n){long r;do{r=sc(64,fd,(long)b,n,0,0,0);}while(r==-4);return r;}
#endif
static void *allocate(ISzAllocPtr a,size_t n){(void)a;return n?allocmem(n):NULL;}
static void deallocate(ISzAllocPtr a,void *p){(void)a;freemem(p);}
static const ISzAlloc alloc={allocate,deallocate};
static SRes input(const ISeqInStream *p,void *buf,size_t *size){
    (void)p;long r=readfd(0,buf,*size);if(r<0)return SZ_ERROR_READ;*size=(size_t)r;return SZ_OK;
}
static size_t output(const ISeqOutStream *p,const void *buf,size_t n){
    (void)p;size_t done=0;while(done<n){long r=writefd(1,(const char*)buf+done,n-done);if(r<=0)break;done+=(size_t)r;}return done;
}
static const ISeqInStream in={input};
static const ISeqOutStream out={output};
static int encode(int level){
    CLzmaEncProps props;LzmaEncProps_Init(&props);
    props.level=level;props.dictSize=1U<<(19+level); /* 1 MiB / 2 MiB */
    props.algo=0;props.btMode=0;props.fb=32;props.mc=16;
    props.numThreads=1;props.writeEndMark=1;
    CLzmaEncHandle enc=LzmaEnc_Create(&alloc);if(!enc)return 1;
    SRes rc=LzmaEnc_SetProps(enc,&props);
    Byte hdr[13];SizeT n=5;
    if(!rc)rc=LzmaEnc_WriteProperties(enc,hdr,&n);
    for(int i=5;i<13;i++)hdr[i]=255; /* unknown size, EOS required */
    if(!rc&&(n!=5||output(&out,hdr,13)!=13))rc=SZ_ERROR_WRITE;
    if(!rc)rc=LzmaEnc_Encode(enc,(ISeqOutStream *)&out,(ISeqInStream *)&in,NULL,&alloc,&alloc);
    LzmaEnc_Destroy(enc,&alloc,&alloc);
    return rc?1:0;
}
static int run(int argc,char **argv){
    if(argc!=2||(*argv[1]!='1'&&*argv[1]!='2')||argv[1][1])return 2;
    return encode(*argv[1]-'0');
}
#ifdef OP6XT_HOST
int main(int argc,char **argv){return run(argc,argv);}
#else
__attribute__((used,noreturn)) void entry(long *sp){
    int rc=run((int)sp[0],(char **)(sp+1));
    sc(94,rc,0,0,0,0,0);__builtin_unreachable();
}
__asm__(".global _start\n.type _start,%function\n_start:\nmov x0,sp\nbl entry\n");
#endif
