/****************************************************************************
 *  noise.cpp — システム共有の手続きノイズ実装 (noise.h 参照)。
 *
 *  SQM の段階的 C++ 移行で最初に C++ 翻訳単位へ移した純粋数値モジュール。
 *  公開関数は noise.h の extern "C" 境界を通し、既存 C コードと shader.core
 *  側から見えるシンボル名を変えない。
 ****************************************************************************/
#include <cmath>
#include <cstdint>

#include "noise.h"

namespace {

constexpr double fade(double t) noexcept
{
    return t*t*t*(t*(t*6-15)+10);
}

} // namespace

double noise_ihash3(int x, int y, int z)
{
    const std::uint32_t ux = static_cast<std::uint32_t>(x);
    const std::uint32_t uy = static_cast<std::uint32_t>(y);
    const std::uint32_t uz = static_cast<std::uint32_t>(z);
    std::uint32_t n = ux*374761393u + uy*668265263u + uz*1274126177u;
    n = (n ^ (n>>13)) * 1274126177u;
    return ((n ^ (n>>16)) & 0x7fffffffu) / static_cast<double>(0x7fffffff);
}

double noise_value3(double x, double y, double z)
{
    const int ix=static_cast<int>(std::floor(x));
    const int iy=static_cast<int>(std::floor(y));
    const int iz=static_cast<int>(std::floor(z));
    const double fx=x-ix, fy=y-iy, fz=z-iz;
    const double ux=fade(fx), uy=fade(fy), uz=fade(fz);
    const double c000=noise_ihash3(ix,iy,iz),     c100=noise_ihash3(ix+1,iy,iz);
    const double c010=noise_ihash3(ix,iy+1,iz),   c110=noise_ihash3(ix+1,iy+1,iz);
    const double c001=noise_ihash3(ix,iy,iz+1),   c101=noise_ihash3(ix+1,iy,iz+1);
    const double c011=noise_ihash3(ix,iy+1,iz+1), c111=noise_ihash3(ix+1,iy+1,iz+1);
    const double x00=c000+ux*(c100-c000), x10=c010+ux*(c110-c010);
    const double x01=c001+ux*(c101-c001), x11=c011+ux*(c111-c011);
    const double y0=x00+uy*(x10-x00), y1=x01+uy*(x11-x01);
    return y0+uz*(y1-y0);
}

double noise_fbm3(double x, double y, double z, int octaves)
{
    double a=0.5, f=1.0, s=0.0, norm=0.0;
    /* IQ式: lacunarity を 2.0 から僅かにずらし、オクターブ毎にドメインを並進させて
       整数格子の相関(軸沿いの繰り返し・ブロック状)を破壊する。 */
    double ox=0.0, oy=0.0, oz=0.0;
    for(int i=0;i<octaves;i++){
        s += a*noise_value3(x*f+ox, y*f+oy, z*f+oz);
        norm += a; f *= 2.02; a *= 0.5;
        ox += 37.13; oy += 17.71; oz += 91.37;
    }
    return norm>0 ? s/norm : 0.0;
}

double noise_hash3f(double x, double y, double z)
{
    x = 17.0*(x*0.3183099 + 0.11 - std::floor(x*0.3183099 + 0.11));
    y = 17.0*(y*0.3183099 + 0.17 - std::floor(y*0.3183099 + 0.17));
    z = 17.0*(z*0.3183099 + 0.13 - std::floor(z*0.3183099 + 0.13));
    const double v = x*y*z*(x+y+z);
    return v - std::floor(v);
}
