lines_case = mktempdir()
lines_year = 2030
lines_timesteps = 24
lines_data_path = joinpath(lines_case, "handoff", "reeds_data")
mkpath(lines_data_path)

write(
    joinpath(lines_data_path, "tran_cap_$(lines_year).csv"),
    """
    r,rr,trtype,MW
    p1,p2,AC,100.0
    p2,p1,AC,50.0
    p3,p2,AC,70.0
    p1,p3,AC,20.0
    """,
)
write(
    joinpath(lines_data_path, "cap_converter_$(lines_year).csv"),
    """
    r,MW
    """,
)
lines_path = R2P.ReEDSdatapaths(lines_case, lines_year)

function line_summary(lines)
    return Dict(
        line.name => (line.region_from, line.region_to, line.forward_cap, line.backward_cap)
        for line in lines
    )
end

@testset "Regions in name order" begin
    lines = line_summary(R2P.process_lines(lines_path, ["p1", "p2", "p3"], lines_timesteps))
    @test sort(collect(keys(lines))) == ["p1|p2|AC", "p1|p3|AC", "p2|p3|AC"]
    @test lines["p1|p2|AC"] == ("p1", "p2", 100.0, 50.0)
    @test lines["p1|p3|AC"] == ("p1", "p3", 20.0, 0.0)
    @test lines["p2|p3|AC"] == ("p2", "p3", 0.0, 70.0)
end

@testset "Regions in reverse name order" begin
    lines = line_summary(R2P.process_lines(lines_path, ["p3", "p2", "p1"], lines_timesteps))
    @test sort(collect(keys(lines))) == ["p2|p1|AC", "p3|p1|AC", "p3|p2|AC"]
    @test lines["p2|p1|AC"] == ("p2", "p1", 50.0, 100.0)
    @test lines["p3|p1|AC"] == ("p3", "p1", 0.0, 20.0)
    @test lines["p3|p2|AC"] == ("p3", "p2", 70.0, 0.0)
end

@testset "Region missing from load data" begin
    @test_throws ErrorException R2P.process_lines(lines_path, ["p1", "p2"], lines_timesteps)
end
